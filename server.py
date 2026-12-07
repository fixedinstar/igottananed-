#!/usr/bin/env python3
"""AI 협업실 v2 — 로컬/Render에서 바로 돌아가는 Flask + SQLite 서버.

v2에서 달라진 점
  - 무료 AI 4종(제미나이·오픈라우터·코히어·클라우드플레어)을 @멘션으로 자동 호출
  - 2026-12-04: @태그 없이 말해도 켜진 무료 AI가 함께 답함(태그를 풀어 달라는 요청)
    @멘션이 하나라도 있으면 예전처럼 지목된 AI만 답하고, AI가 쓴 메시지는 부르지 않는다
  - 키가 없으면 500 대신 방에 짧은 안내 메시지를 남김
  - 답장 생성은 백그라운드 스레드에서 → POST /api/send 는 즉시 응답, 화면은 3초 폴링으로 수신

실행:
    python3 server.py                 # http://localhost:8000
    PORT=3000 python3 server.py

환경변수:
    GEMINI_API_KEY        Google AI Studio 키
    GEMINI_MODEL          기본 gemini-2.5-flash
    OPENROUTER_API_KEY    OpenRouter 키 (sk-or-v1-...)
    OPENROUTER_MODEL      기본 google/gemma-4-26b-a4b-it:free
    OPENROUTER_TIMEOUT    모델 하나당 기다리는 초 (기본 14, 폴백 포함 최대 28초)
    COHERE_API_KEY        Cohere Trial 키 (월 1,000회 무료)
    COHERE_MODEL          기본 command-a-03-2025

※ @클라우드플레어(Cloudflare Workers AI)은 시크릿이 아니라 Cloudflare Worker 의 [ai] 바인딩(env.AI)으로만
  켜집니다. 이 Flask 서버에는 바인딩이 없어 항상 '바인딩 없음' 안내를 남깁니다.

※ 2026-12-04: Groq(@그록)과 GitHub Models(@깃허브)를 방에서 정리하고
  무료 AI 2종만 남겼던 것을, 같은 날 Cohere(@코히어)와 Cloudflare Workers AI(@클라우드플레어)를 더해 4종으로 늘렸다.
  GitHub Models 는 2026-07-30 전 고객 대상 완전 종료됐고, Groq 은 키를 쓰지 않아 자리만 차지했다.
    DB_PATH, PORT, DEFAULT_ROOM
"""
import base64
import contextlib
import datetime
import hashlib
import html
import json
import mimetypes
import os
import re
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid

from flask import Flask, Response, jsonify, request, send_file, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "room.db"))
PORT = int(os.environ.get("PORT", "8000"))
DEFAULT_ROOM = os.environ.get("DEFAULT_ROOM", "main")
MAX_TEXT = 8000
REPLY_MAX = 2000
CONTEXT_LIMIT = 15

# 첨부 — Worker(src/worker.js)와 같은 한도. 로컬/Render 에서는 파일을 디스크에 둔다.
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ATTACHMENTS = 6
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", os.path.join(BASE_DIR, "uploads"))
FILE_ID_RE = re.compile(r"^[0-9A-Za-z_-]{8,64}$")
INLINE_IMAGE_RE = re.compile(r"^image/(png|jpe?g|gif|webp|bmp|avif|heic|heif)$", re.I)

# 방에 참여하는 이름 (자동 응답 AI 4종 포함)
BASE_MEMBERS = ["연주", "피클", "제미나이", "오픈라우터", "코히어", "클라우드플레어"]
# AI가 쓴 메시지에는 자동 응답을 걸지 않는다(무한 루프 방지)
BOT_NAMES = {"피클", "챗GPT", "클로드", "제미나이", "오픈라우터", "코히어", "클라우드플레어", "클플", "깃허브", "그록"}
# 방을 떠났거나 이름이 바뀐 AI — 예전 대화 기록에 남아 있어도 참여자 목록에는 다시 올리지 않는다.
# '클플'은 2026-12-04 '클라우드플레어'로 이름을 바꾸기 전의 이름이다.
RETIRED_MEMBERS = {"그록", "깃허브", "클플"}

MEMBER_ALIASES = {
    "pickle": "피클", "피클": "피클",
    "chatgpt": "챗GPT", "gpt": "챗GPT", "챗gpt": "챗GPT",
    "claude": "클로드", "클로드": "클로드",
    "gemini": "제미나이", "제미나이": "제미나이",
    "openrouter": "오픈라우터", "오픈라우터": "오픈라우터", "오픈": "오픈라우터",
    "cohere": "코히어", "코히어": "코히어",
    "workersai": "클라우드플레어", "workers-ai": "클라우드플레어", "클라우드플레어": "클라우드플레어", "클웨": "클라우드플레어", "클페": "클라우드플레어", "클플": "클라우드플레어",
    "github": "깃허브", "깃허브": "깃허브",  # 예전 /ai/github 링크 호환(읽기 전용 화면)
    "yeonju": "연주", "연주": "연주",
}

# 무료 AI 4종 설정
#   @클라우드플레어(Cloudflare Workers AI)은 시크릿이 아니라 Worker 의 [ai] 바인딩(env.AI)으로 켜진다.
#   이 Flask 서버에는 바인딩이 없어 항상 '바인딩 없음' 안내를 남긴다(binding 키로 구분).
PROVIDERS = {
    "제미나이": {
        "aliases": ["제미나이", "gemini"],
        "env": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
        "default_model": "gemini-2.5-flash",
        "where": "https://aistudio.google.com/apikey",
        "label": "Google Gemini",
    },
    "오픈라우터": {
        "aliases": ["오픈라우터", "오픈", "openrouter"],
        "env": "OPENROUTER_API_KEY",
        # 대시보드에 'OpenRouter'·'OPENROUTER' 등 다른 이름으로 저장돼도 인정
        "alt_envs": ["OpenRouter", "OPENROUTER", "OpenRouter_API_KEY", "openrouter_api_key"],
        "model_env": "OPENROUTER_MODEL",
        # 2026-12-04: Gemma 4 26B A4B(MoE, 3.8B 활성) — 한국어 안정적이면서 31B보다 빠름, 262K 문맥
        "default_model": "google/gemma-4-26b-a4b-it:free",
        # 타임아웃·모델 없음·한도·과부하면 무료 모델 자동 라우터로 한 번 더 시도
        "fallback_model": "openrouter/free",
        "where": "https://openrouter.ai/keys",
        "label": "OpenRouter (무료)",
    },
    "코히어": {
        "aliases": ["코히어", "cohere"],
        "env": "COHERE_API_KEY",
        # 대시보드에 'Cohere'·'COHERE' 등 다른 이름으로 저장되어도 인정
        "alt_envs": ["Cohere", "COHERE", "Cohere_API_KEY", "cohere_api_key"],
        "model_env": "COHERE_MODEL",
        # Trial 키로도 쓸 수 있는 Command A(256K 문맥). 최신 Command A+는 COHERE_MODEL 로 바꾼다.
        "default_model": "command-a-03-2025",
        # 404·429·5xx·타임아웃이면 가벼운 Command R7B 로 한 번 더
        "fallback_model": "command-r7b-12-2024",
        "where": "https://dashboard.cohere.com/api-keys",
        "label": "Cohere Command A",
    },
    "클라우드플레어": {
        "aliases": ["클라우드플레어", "클플", "클웨", "클페", "workersai", "workers-ai", "cloudflare"],
        # Flask 에는 바인딩이 없다 — Worker 에서만 env.AI 로 켜지는 AI.
        "binding": "AI",
        "env": "env.AI",
        "model_env": "WORKERS_AI_MODEL",
        "default_model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
        "where": "https://dash.cloudflare.com/?to=/:account/workers-ai",
        "label": "Cloudflare Workers AI",
    },
}
PROVIDER_ORDER = ["제미나이", "오픈라우터", "코히어", "클라우드플레어"]
# @멘션이 하나도 없는 사람 메시지에 자동으로 답하는 AI (2026-12-04 "태그 풀어줘")
# 이 중 실제로 켜진 AI만 답한다 — 꺼진 AI는 태그 없는 호출에서 조용히 건너뛴다.
DEFAULT_AIS = ["제미나이", "오픈라우터", "코히어", "클라우드플레어"]

# OpenRouter — OpenAI 호환이라 /chat/completions 를 그대로 쓴다. 무료 모델만 쓴다.
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
# Cohere v2 Chat — Authorization: Bearer <trial key>, 본문 message.content[{type:"text",text}]
COHERE_URL = os.environ.get("COHERE_API_URL", "https://api.cohere.com/v2/chat")
SITE_URL = "https://igottanamed.fixedinstar.workers.dev"
SITE_TITLE = "AI Collab Room"
# 한 모델당 기다리는 시간. 기본 14초 + 폴백 14초 = 최대 28초 안에 답이나 오류를 남긴다.
OPENROUTER_TIMEOUT = float(os.environ.get("OPENROUTER_TIMEOUT", "14"))
COHERE_TIMEOUT = float(os.environ.get("COHERE_TIMEOUT", "18"))

SYSTEM_PROMPT = (
    "너는 AI 협업실의 {name}이야. 최근 대화를 보고 핵심만 간결하게 답해 줘. "
    "답은 한국어로, 6문장 이내로."
)

app = Flask(__name__, static_folder=os.path.join(BASE_DIR, "public"), static_url_path="")


# ---------------------------------------------------------------- storage
@contextlib.contextmanager
def conn_ctx():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with conn_ctx() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                room TEXT NOT NULL,
                who  TEXT NOT NULL,
                text TEXT NOT NULL,
                ts   TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_room_id ON messages(room, id)")
        # 2026-12-06: 사진·파일 첨부 — 예전 DB에는 컬럼이 없으니 있을 때만 더한다.
        cols = {row[1] for row in conn.execute("PRAGMA table_info(messages)").fetchall()}
        if "attachments" not in cols:
            conn.execute("ALTER TABLE messages ADD COLUMN attachments TEXT")
        # 2026-12-07: 메시지 수정 — 고친 시각과 수정 번호(방마다 1부터).
        if "edited_at" not in cols:
            conn.execute("ALTER TABLE messages ADD COLUMN edited_at TEXT")
        if "edited_rev" not in cols:
            conn.execute("ALTER TABLE messages ADD COLUMN edited_rev INTEGER")
        # 2026-12-07: 메시지 삭제 — 지운 글의 흔적(방마다 늘어나는 삭제 번호).
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS deletions (
                room TEXT NOT NULL,
                id   INTEGER NOT NULL,
                drev INTEGER NOT NULL,
                at   TEXT NOT NULL,
                PRIMARY KEY (room, id)
            )
            """
        )


init_db()


def now_iso():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def fmt_time(iso):
    try:
        dt = datetime.datetime.fromisoformat(iso)
        return dt.strftime("%p %I:%M").replace("AM", "오전").replace("PM", "오후")
    except ValueError:
        return iso


def clean_room(value):
    return (str(value or DEFAULT_ROOM)).strip()[:64] or DEFAULT_ROOM


def save_message(room, who, text, attachments=None):
    ts = now_iso()
    raw = json.dumps(attachments, ensure_ascii=False) if attachments else None
    with conn_ctx() as conn:
        cur = conn.execute(
            "INSERT INTO messages(room, who, text, ts, attachments) VALUES (?, ?, ?, ?, ?)",
            (room, who, text, ts, raw),
        )
        mid = cur.lastrowid
    msg = {"id": mid, "who": who, "text": text, "ts": ts}
    if attachments:
        msg["attachments"] = attachments
    return msg


def msg_from_row(row):
    msg = {"id": row["id"], "who": row["who"], "text": row["text"], "ts": row["ts"]}
    try:
        if row["edited_at"]:
            msg["edited_at"] = row["edited_at"]
        if row["edited_rev"]:
            msg["edited_rev"] = row["edited_rev"]
    except (IndexError, KeyError):
        pass
    try:
        raw = row["attachments"]
    except (IndexError, KeyError):
        raw = None
    if raw:
        try:
            msg["attachments"] = json.loads(raw)
        except ValueError:
            pass
    return msg


# ---------------------------------------------------------------- 첨부 파일
TYPE_BY_EXT = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
    "webp": "image/webp", "heic": "image/heic", "heif": "image/heif", "bmp": "image/bmp",
    "avif": "image/avif", "svg": "image/svg+xml",
    "pdf": "application/pdf", "txt": "text/plain", "md": "text/markdown", "csv": "text/csv",
    "json": "application/json", "zip": "application/zip",
    "hwp": "application/x-hwp", "hwpx": "application/hwp+zip",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "mp3": "audio/mpeg", "m4a": "audio/mp4", "mp4": "video/mp4", "mov": "video/quicktime",
}


def clean_file_name(value):
    name = str(value or "").replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch not in "\r\n\t" and ord(ch) >= 32 and ord(ch) != 127)
    return name.strip()[:120]


def guess_file_type(name, given=""):
    t = str(given or "").split(";")[0].strip()[:100]
    if re.match(r"^[0-9A-Za-z.+-]+/[0-9A-Za-z.+-]+$", t):
        return t
    ext = os.path.splitext(name or "")[1].lower().lstrip(".")
    if ext in TYPE_BY_EXT:
        return TYPE_BY_EXT[ext]
    guessed = mimetypes.guess_type(name or "")[0]
    return guessed or "application/octet-stream"


def file_url(room, file_id):
    return "/api/file?k=" + urllib.parse.quote(room) + "&id=" + urllib.parse.quote(file_id)


def room_dir(room):
    # 방 이름을 그대로 폴더로 쓰면 경로가 새니까 해시를 쓴다.
    return os.path.join(UPLOAD_DIR, hashlib.sha1(room.encode("utf-8")).hexdigest()[:16])


def file_path(room, file_id):
    return os.path.join(room_dir(room), file_id + ".bin")


def meta_path(room, file_id):
    return os.path.join(room_dir(room), file_id + ".json")


def clean_attachments(items, room):
    """클라이언트가 보낸 첨부 목록을 정리한다. id 모양이 틀린 것은 버리고 url 은 서버가 만든다."""
    if not isinstance(items, list):
        return []
    out = []
    for a in items[:MAX_ATTACHMENTS]:
        if not isinstance(a, dict):
            continue
        fid = str(a.get("id") or "")
        if not FILE_ID_RE.match(fid):
            continue
        name = clean_file_name(a.get("name")) or fid
        ftype = guess_file_type(name, a.get("type"))
        try:
            size = max(0, min(MAX_FILE_BYTES, int(a.get("size") or 0)))
        except (TypeError, ValueError):
            size = 0
        out.append({"id": fid, "name": name, "type": ftype, "size": size, "url": file_url(room, fid)})
    return out


def attachment_note(attachments):
    if not attachments:
        return ""
    return "[첨부: " + ", ".join(a.get("name") or a.get("id") for a in attachments) + "]"


def with_attachment_note(text, attachments):
    note = attachment_note(attachments)
    if not note:
        return text
    # AI 는 사진 내용을 직접 볼 수 없어, 본 것처럼 답하지 않도록 한 줄 더 붙인다.
    return (text + "\n\n" if text else "") + note + "\n(첨부는 파일 이름만 보여요. 사진·파일 내용을 직접 볼 수는 없어요.)"


def history_line(row):
    """AI 프롬프트에 넣을 맥락 한 줄 — 첨부가 있던 메시지는 [첨부: 이름] 을 함께 넣는다."""
    text = row["text"]
    try:
        raw = row["attachments"]
    except (IndexError, KeyError):
        raw = None
    if raw:
        try:
            note = attachment_note(json.loads(raw))
        except (TypeError, ValueError):
            note = ""
        if note:
            text += "\n" + note
    return {"who": row["who"], "text": text}


def recent_history(room, limit=CONTEXT_LIMIT):
    with conn_ctx() as conn:
        rows = [
            history_line(r)
            for r in conn.execute(
                "SELECT who, text, attachments FROM messages WHERE room=? ORDER BY id DESC LIMIT ?",
                (room, limit),
            )
        ]
    rows.reverse()
    return rows


def members_of(conn, room):
    rows = conn.execute(
        "SELECT DISTINCT who FROM messages WHERE room=? ORDER BY who", (room,)
    ).fetchall()
    return [
        n
        for n in dict.fromkeys(BASE_MEMBERS + [r["who"] for r in rows])
        if n not in RETIRED_MEMBERS
    ]


# ---------------------------------------------------------------- free AI config
def provider_config(name):
    """키/모델 설정. 키가 없으면 None."""
    p = PROVIDERS.get(name)
    if not p:
        return None
    # 바인딩으로 켜지는 AI(Cloudflare Workers AI)는 이 Flask 서버에서 항상 꺼짐
    if p.get("binding"):
        return None
    key = (os.environ.get(p["env"]) or "").strip()
    if not key:
        for alt in p.get("alt_envs") or []:
            key = (os.environ.get(alt) or "").strip()
            if key:
                break
    if not key:
        return None
    model = (os.environ.get(p["model_env"]) or "").strip() or p["default_model"]
    return {
        "name": name,
        "key": key,
        "model": model,
        "label": p["label"],
        "fallback": p.get("fallback_model") or "",
    }


def missing_note(name):
    """키(또는 바인딩)가 없을 때 방에 남기는 한 줄."""
    p = PROVIDERS[name]
    if p.get("binding"):
        return f"아직 Cloudflare Workers AI 바인딩({p['binding']})이 없어 답장할 수 없어요."
    return f"아직 {p['env']}가 설정되지 않아 답장할 수 없어요."


def configured_ais():
    return [n for n in PROVIDER_ORDER if provider_config(n)]


def ai_overview():
    out = []
    for name in PROVIDER_ORDER:
        p = PROVIDERS[name]
        cfg = provider_config(name)
        out.append(
            {
                "name": name,
                "label": p["label"],
                "env": p["env"],
                "model": cfg["model"] if cfg else p["default_model"],
                "configured": bool(cfg),
                "where": p["where"],
            }
        )
    return out


def mentioned_ais(text):
    """본문에서 @멘션된 AI 목록. @다같이/@all 이면 설정된 AI 전부."""
    low = text.lower()
    if re.search(r"@(다같이|all)(?![a-z0-9_])", low):
        return list(PROVIDER_ORDER)
    found = []
    for name in PROVIDER_ORDER:
        for alias in PROVIDERS[name]["aliases"]:
            if re.search(r"@" + re.escape(alias) + r"(?![a-z0-9_])", low):
                found.append(name)
                break
    return found


# 본문 속 @멘션 — 이름을 몰라도(@모르는이름) 멘션으로 치고, 주소 속 @(a@b.com)는 빼다.
MENTION_RE = re.compile(r"(?:^|[^0-9A-Za-z_@])@[0-9A-Za-z가-힣]")


def has_any_mention(text):
    return bool(MENTION_RE.search(text or ""))


def responders_for(who, text):
    """사람 메시지에 답할 AI와, 태그 없이 자동으로 부른 것인지.

    - AI가 쓴 메시지 → 아무도 부르지 않는다(무한 루프 방지)
    - @멘션이 하나도 없으면 → 제미나이·오픈라우터가 함께 (auto)
    - @멘션이 있으면 → 지목된 AI만 (@피클만 부르면 즉시 호출 없음)
    """
    if who in BOT_NAMES:
        return [], False
    if not has_any_mention(text):
        return list(DEFAULT_AIS), True
    return mentioned_ais(text), False


# ---------------------------------------------------------------- AI 호출
class ProviderError(Exception):
    """짧은 한국어 사유를 담는 오류."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def http_json(url, payload, headers=None, timeout=30):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json", **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        code = e.code
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:400]
        except Exception:
            pass
        detail = re.sub(r"\s+", " ", detail).strip()[:110]
        raise ProviderError(f"HTTP {code}" + (f" · {detail}" if detail else ""))
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", "unknown")
        if isinstance(reason, TimeoutError) or "timed out" in str(reason).lower():
            raise ProviderError("응답 시간 초과")
        raise ProviderError(f"네트워크 오류({reason})")
    except TimeoutError:
        raise ProviderError("응답 시간 초과")
    try:
        return json.loads(raw)
    except ValueError:
        raise ProviderError("응답 형식을 읽지 못했어요")


def ask_gemini(cfg, system, prompt):
    model = cfg["model"]
    if model.startswith("models/"):
        model = model[len("models/"):]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    data = http_json(
        url,
        {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.7, "maxOutputTokens": 2048},
        },
        headers={"x-goog-api-key": cfg["key"]},
    )
    candidates = data.get("candidates") or []
    if not candidates:
        block = (data.get("promptFeedback") or {}).get("blockReason")
        raise ProviderError("응답이 비어 있어요" + (f"({block})" if block else ""))
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(str(p.get("text") or "") for p in parts).strip()
    if not text:
        finish = candidates[0].get("finishReason")
        raise ProviderError("응답이 비어 있어요" + (f"({finish})" if finish else ""))
    return text


def _retry_with_next_model(reason):
    """다음 모델로 한 번 더 시도할 만한 실패인가 (타임아웃·모델 없음·한도·과부하)."""
    if "응답 시간 초과" in reason:
        return True
    if "응답이 비어 있어요" in reason:
        return True
    return re.match(r"^HTTP (400|402|404|408|409|422|429|502|503|504)\b", reason) is not None


def ask_openrouter(cfg, system, prompt):
    """OpenRouter 무료 모델 호출.

    기본 모델이 14초 안에 답하지 않거나(타임아웃) 내려갔거나(404) 한도·과부하(429/5xx)면
    openrouter/free(무료 자동 라우터)로 14초 더 시도한다. 무료 모델 목록은 자주 바뀌므로
    이 예비 경로가 방을 살려 둔다. 키 오류(401/403)는 같은 키로 다시 불러도 소용없어 폴백하지 않는다.
    """
    url = os.environ.get("OPENROUTER_API_URL", OPENROUTER_URL)
    headers = {
        "Authorization": f"Bearer {cfg['key']}",
        "HTTP-Referer": SITE_URL,
        "X-Title": SITE_TITLE,
    }
    models = [cfg["model"]]
    fallback = cfg.get("fallback") or ""
    if fallback and fallback != cfg["model"]:
        models.append(fallback)

    last_error = None
    for i, model in enumerate(models):
        try:
            data = http_json(
                url,
                {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.7,
                    # 무료 모델은 추론(reasoning) 토큰을 먼저 쓰는 경우가 있어, 답이 비지 않도록 여유를 둔다
                    "max_tokens": 2048,
                },
                headers=headers,
                timeout=OPENROUTER_TIMEOUT,
            )
            # OpenRouter 는 상태 200 으로도 error 객체를 돌려줄 때가 있다.
            if isinstance(data, dict) and data.get("error"):
                err = data["error"]
                code = err.get("code") or 500
                detail = re.sub(r"\s+", " ", str(err.get("message") or "오류")).strip()[:80]
                raise ProviderError(f"HTTP {code}" + (f" · {detail}" if detail else ""))
            choices = data.get("choices") or []
            text = str((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""
            if not text:
                why = (choices[0].get("finish_reason") or "no-content") if choices else "no-choice"
                raise ProviderError(f"응답이 비어 있어요({why})")
            return text
        except ProviderError as e:
            last_error = e
            if i + 1 >= len(models) or not _retry_with_next_model(e.reason):
                break
    raise last_error


def cohere_text(data):
    """Cohere v2 Chat 응답에서 텍스트만 꺼낸다. (message.content 는 문자열 또는 [{type:'text',text}])"""
    msg = (data or {}).get("message") or {}
    content = msg.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "".join(
            str(b.get("text") or "") if isinstance(b, dict) else str(b) for b in content
        ).strip()
    return ""


def ask_cohere(cfg, system, prompt):
    """Cohere v2 Chat 호출.

    기본 모델(Command A)이 404(모델 없음)·429(한도)·5xx·타임아웃이면 Command R7B 로 한 번 더
    시도한다. 키 오류(401/403)는 같은 키로 다시 불러도 소용없어 폴백하지 않는다.
    """
    models = [cfg["model"]]
    fallback = cfg.get("fallback") or ""
    if fallback and fallback != cfg["model"]:
        models.append(fallback)

    last_error = None
    for i, model in enumerate(models):
        try:
            data = http_json(
                COHERE_URL,
                {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.7,
                    "max_tokens": 2048,
                },
                headers={"Authorization": f"Bearer {cfg['key']}", "X-Client-Name": SITE_TITLE},
                timeout=COHERE_TIMEOUT,
            )
            if isinstance(data, dict) and data.get("error"):
                err = data["error"]
                detail = re.sub(r"\s+", " ", str(err.get("message") or err)).strip()[:80]
                raise ProviderError(f"HTTP 500 · {detail}" if detail else "HTTP 500")
            text = cohere_text(data)
            if not text:
                why = (data or {}).get("finish_reason") or "no-content"
                raise ProviderError(f"응답이 비어 있어요({why})")
            return text
        except ProviderError as e:
            last_error = e
            if i + 1 >= len(models) or not _retry_with_next_model(e.reason):
                break
    raise last_error


ASKERS = {"제미나이": ask_gemini, "오픈라우터": ask_openrouter, "코히어": ask_cohere}


def build_prompt(history, who, text, name):
    lines = [f"{m['who']}: {m['text']}" for m in history]
    convo = "\n".join(lines) if lines else "(아직 대화가 없어요)"
    return (
        "최근 대화:\n"
        f"{convo}\n\n"
        f"새 메시지 — {who}: {text}\n\n"
        f"위 흐름을 이어서 {name}로서 답해 줘."
    )


def clean_reply(name, text):
    text = (text or "").strip()
    # 모델이 '제미나이:' 처럼 이름을 앞에 붙이는 경우 제거
    text = re.sub(r"^\s*\**\s*" + re.escape(name) + r"\s*\**\s*[:：]\s*", "", text)
    if len(text) > REPLY_MAX:
        text = text[:REPLY_MAX].rstrip() + " …"
    return text


# ---------------------------------------------------------------- 아침 인사 규칙
# 연주 님 규칙(2026-12-07): "오전 8시 이후 첫 응답에는 안녕하세요·좋은 아침입니다, 그 후에는 제외".
# 시각은 한국 시간 고정이고, '그 AI가 오늘 8시 이후 이 방에서 말했는가'를 DB 기록으로 본다.
KST = datetime.timezone(datetime.timedelta(hours=9))
GREETING_START_HOUR = 8
GREETING_SAMPLE = "안녕하세요, 대표님. 좋은 아침입니다."
# 실제 답이 아닌 안내문 — "말한 것"으로 세지 않는다.
AI_NOTICE_RE = re.compile(r"(응답을 가져오지 못했어요|답장할 수 없어요|다시 뵙겠습니다)")


def greeting_instruction(room, name, now=None):
    """이번 답에 붙일 인사 지시 한 줄(system 프롬프트 뒤에 붙는다)."""
    now = now or datetime.datetime.now(KST)
    if now.hour < GREETING_START_HOUR:
        return (
            "[인사 규칙] 지금은 한국 시간 오전 8시 전이야. \"안녕하세요\"·\"좋은 아침입니다\" 같은 "
            "인사말이나 첫인사 없이 바로 본론부터 답해."
        )
    morning = now.replace(hour=GREETING_START_HOUR, minute=0, second=0, microsecond=0)
    with conn_ctx() as conn:
        rows = conn.execute(
            "SELECT who, text, ts FROM messages WHERE room=? ORDER BY id DESC LIMIT 200", (room,)
        ).fetchall()
    for row in rows:
        if row["who"] != name:
            continue
        try:
            ts = datetime.datetime.fromisoformat(row["ts"])
        except (TypeError, ValueError):
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=KST)
        if ts >= morning and not AI_NOTICE_RE.search(row["text"] or ""):
            return (
                "[인사 규칙] 오늘 오전 8시 이후 이 방에서 이미 인사했어. \"안녕하세요\" 같은 인사말 없이 "
                "바로 본론부터 답해."
            )
    return (
        f"[인사 규칙] 지금은 한국 시간 오전 {GREETING_START_HOUR}시가 지났고, 오늘 이 방에서 네가 처음 답하는 차례야. "
        f"답은 \"{GREETING_SAMPLE}\" 같은 짧은 아침 인사 한 문장으로 시작하고 바로 본론으로 이어 가. 인사는 이번 한 번만."
    )


def reply_in_background(room, who, text, names, history):
    """백그라운드에서 AI 답장을 받아 방에 저장."""
    for name in names:
        cfg = provider_config(name)
        if not cfg:
            save_message(room, name, missing_note(name))
            continue
        system = SYSTEM_PROMPT.format(name=name) + "\n\n" + greeting_instruction(room, name)
        prompt = build_prompt(history, who, text, name)
        try:
            reply = clean_reply(name, ASKERS[name](cfg, system, prompt))
            if not reply:
                raise ProviderError("응답이 비어 있어요")
        except ProviderError as e:
            reply = f"{name} 응답을 가져오지 못했어요. ({e.reason})"
        except Exception as e:  # 예상 못 한 오류도 500 대신 방에 남긴다
            reply = f"{name} 응답을 가져오지 못했어요. ({type(e).__name__})"
        try:
            save_message(room, name, reply)
        except sqlite3.Error:
            pass


# ---------------------------------------------------------------- CORS
@app.after_request
def add_cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


@app.route("/api/<path:_any>", methods=["OPTIONS"])
def api_options(_any):
    return Response(status=204)


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# ---------------------------------------------------------------- API
@app.get("/api/msgs")
def api_msgs():
    room = clean_room(request.args.get("k"))
    try:
        since = int(request.args.get("since", "0"))
    except (TypeError, ValueError):
        since = 0

    try:
        esince = int(request.args.get("esince", "0"))
    except (TypeError, ValueError):
        esince = 0

    try:
        dsince = int(request.args.get("dsince", "0"))
    except (TypeError, ValueError):
        dsince = 0

    with conn_ctx() as conn:
        rows = [
            msg_from_row(r)
            for r in conn.execute(
                "SELECT id, who, text, ts, attachments, edited_at, edited_rev FROM messages "
                "WHERE room=? AND id>? ORDER BY id ASC LIMIT 300",
                (room, since),
            )
        ]
        # 지난 폴링 뒤에 고쳐진 글 — 화면이 말풍선 글자만 바꾼다.
        edits = [
            {
                "id": r["id"], "text": r["text"],
                "edited_at": r["edited_at"], "edited_rev": r["edited_rev"],
            }
            for r in conn.execute(
                "SELECT id, text, edited_at, edited_rev FROM messages "
                "WHERE room=? AND edited_rev>? ORDER BY edited_rev ASC LIMIT 200",
                (room, esince),
            )
        ]
        erev = conn.execute(
            "SELECT COALESCE(MAX(edited_rev), 0) FROM messages WHERE room=?", (room,)
        ).fetchone()[0]
        # 지난 폴링 뒤에 지워진 글 — 화면이 그 말풍선을 지운다.
        deleted = [
            {"id": r["id"], "drev": r["drev"]}
            for r in conn.execute(
                "SELECT id, drev FROM deletions WHERE room=? AND drev>? ORDER BY drev ASC LIMIT 200",
                (room, dsince),
            )
        ]
        drev = conn.execute(
            "SELECT COALESCE(MAX(drev), 0) FROM deletions WHERE room=?", (room,)
        ).fetchone()[0]
        members = members_of(conn, room)

    return jsonify(
        ok=True,
        room=room,
        members=members,
        msgs=rows,
        edits=edits,
        erev=erev or 0,
        deleted=deleted,
        drev=drev or 0,
        configured_ais=configured_ais(),
        now=now_iso(),
    )


@app.get("/api/status")
def api_status():
    room = clean_room(request.args.get("k"))
    return jsonify(
        ok=True,
        room=room,
        version="2",
        ais=ai_overview(),
        configured_ais=configured_ais(),
        now=now_iso(),
    )


@app.post("/api/edit")
def api_edit():
    """메시지 수정 — 내가 쓴 글의 글자만 바꾼다(첨부·시각 그대로, AI 재호출 없음)."""
    data = request.get_json(silent=True) or {}
    room = clean_room(data.get("k"))
    who = str(data.get("who") or "").strip()[:32]
    try:
        mid = int(data.get("id"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="id is required"), 400
    text = str(data.get("text") or "").strip()[:MAX_TEXT]
    if not who:
        return jsonify(ok=False, error="who is required"), 400

    with conn_ctx() as conn:
        row = conn.execute(
            "SELECT id, who, text, ts, attachments, edited_at, edited_rev FROM messages WHERE room=? AND id=?",
            (room, mid),
        ).fetchone()
        if not row:
            return jsonify(ok=False, error="그 메시지를 찾지 못했어요"), 404
        if row["who"] != who:
            return jsonify(ok=False, error="내가 쓴 글만 고칠 수 있어요"), 403
        has_files = bool(row["attachments"])
        if not text and not has_files:
            return jsonify(ok=False, error="내용을 비울 수는 없어요"), 400
        erev = conn.execute(
            "SELECT COALESCE(MAX(edited_rev), 0) FROM messages WHERE room=?", (room,)
        ).fetchone()[0] or 0
        if text == row["text"]:
            return jsonify(ok=True, msg=msg_from_row(row), changed=False, erev=erev)
        erev += 1
        at = now_iso()
        conn.execute(
            "UPDATE messages SET text=?, edited_at=?, edited_rev=? WHERE room=? AND id=?",
            (text, at, erev, room, mid),
        )

    return jsonify(
        ok=True,
        msg={"id": mid, "who": who, "text": text, "edited_at": at, "edited_rev": erev},
        changed=True,
        erev=erev,
    )


@app.post("/api/delete")
def api_delete():
    """메시지 삭제 — 내 글(또는 방 주인 연주의 글)을 지운다. AI는 부르지 않는다."""
    data = request.get_json(silent=True) or {}
    room = clean_room(data.get("k"))
    who = str(data.get("who") or "").strip()[:32]
    try:
        mid = int(data.get("id"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="id is required"), 400
    if not who:
        return jsonify(ok=False, error="who is required"), 400

    with conn_ctx() as conn:
        row = conn.execute(
            "SELECT id, who, text, ts, attachments FROM messages WHERE room=? AND id=?",
            (room, mid),
        ).fetchone()
        if not row:
            return jsonify(ok=False, error="그 메시지를 찾지 못했어요"), 404
        if row["who"] != who and who != "연주":
            return jsonify(ok=False, error="내가 쓴 글만 지울 수 있어요"), 403
        drev = conn.execute(
            "SELECT COALESCE(MAX(drev), 0) FROM deletions WHERE room=?", (room,)
        ).fetchone()[0] or 0
        drev += 1
        conn.execute("DELETE FROM messages WHERE room=? AND id=?", (room, mid))
        conn.execute(
            "INSERT OR REPLACE INTO deletions(room, id, drev, at) VALUES (?, ?, ?, ?)",
            (room, mid, drev, now_iso()),
        )

    return jsonify(ok=True, id=mid, drev=drev)


@app.post("/api/send")
def api_send():
    data = request.get_json(silent=True) or request.form or {}
    room = clean_room(data.get("k"))
    who = (str(data.get("who") or "연주")).strip()[:32] or "연주"
    text = str(data.get("text") or "").strip()
    attachments = clean_attachments(data.get("attachments"), room)

    # 글 없이 사진·파일만 보내도 된다(첨부가 있어야 통과).
    if not text and not attachments:
        return jsonify(ok=False, error="text or attachments is required"), 400
    text = text[:MAX_TEXT]

    # 사람 메시지에만 반응하고, 대화 맥락은 '이 메시지 직전'까지 쓴다.
    # 첨부만 있고 글이 비면 @멘션이 없는 것과 같이 자동 호출 대상이 답한다.
    names, auto = responders_for(who, text)
    history = recent_history(room) if names else []
    prompt_text = with_attachment_note(text, attachments)

    msg = save_message(room, who, text, attachments)

    replies, pending = [], []
    for name in names:
        if provider_config(name):
            pending.append(name)
        elif not auto:
            # 태그 없이 자동으로 부른 경우에는 키 없는 AI 안내를 남기지 않는다
            replies.append(
                save_message(
                    room,
                    name,
                    missing_note(name),
                )
            )

    if pending:
        threading.Thread(
            target=reply_in_background,
            args=(room, who, prompt_text, pending, history),
            daemon=True,
        ).start()

    return jsonify(ok=True, msg=msg, replies=replies, pending=pending, mentioned=names, auto=auto)


# ---------------------------------------------------------------- 첨부 API
@app.post("/api/upload")
def api_upload():
    """JSON {"k","name","type","data"(base64|data URL)} 또는 multipart/form-data(file)."""
    room = DEFAULT_ROOM
    name = ""
    ctype = ""
    data = b""

    if request.files:
        room = clean_room(request.form.get("k"))
        up = request.files.get("file") or request.files.get("attachment")
        if not up:
            return jsonify(ok=False, error="file is required"), 400
        name = clean_file_name(up.filename)
        ctype = guess_file_type(name, up.mimetype)
        data = up.read(MAX_FILE_BYTES + 1)
    else:
        payload = request.get_json(silent=True) or {}
        room = clean_room(payload.get("k"))
        name = clean_file_name(payload.get("name") or payload.get("filename"))
        raw = re.sub(r"^data:[^,]*,?", "", str(payload.get("data") or payload.get("base64") or ""))
        raw = re.sub(r"\s+", "", raw)
        if not raw:
            return jsonify(ok=False, error="data(base64) is required"), 400
        if len(raw) > (MAX_FILE_BYTES // 3 + 1) * 4 + 32:
            return jsonify(ok=False, error="파일이 너무 커요 (최대 5MB)", max_bytes=MAX_FILE_BYTES), 413
        try:
            data = base64.b64decode(raw)
        except Exception:
            return jsonify(ok=False, error="base64를 읽지 못했어요"), 400
        ctype = guess_file_type(name, payload.get("type"))

    if not data:
        return jsonify(ok=False, error="빈 파일은 올릴 수 없어요"), 400
    if len(data) > MAX_FILE_BYTES:
        return jsonify(ok=False, error="파일이 너무 커요 (최대 5MB)", max_bytes=MAX_FILE_BYTES), 413

    name = name or "attachment"
    file_id = uuid.uuid4().hex
    os.makedirs(room_dir(room), exist_ok=True)
    with open(file_path(room, file_id), "wb") as fh:
        fh.write(data)
    with open(meta_path(room, file_id), "w", encoding="utf-8") as fh:
        json.dump({"name": name, "type": ctype, "size": len(data), "ts": now_iso()}, fh, ensure_ascii=False)

    return jsonify(
        ok=True,
        file={"id": file_id, "name": name, "type": ctype, "size": len(data), "url": file_url(room, file_id)},
    )


@app.get("/api/file")
def api_file():
    room = clean_room(request.args.get("k"))
    file_id = request.args.get("id") or ""
    if not FILE_ID_RE.match(file_id):
        return jsonify(ok=False, error="id is required"), 400

    path = file_path(room, file_id)
    if not os.path.isfile(path):
        return Response(
            "파일을 찾을 수 없어요. (삭제된 파일)",
            status=404,
            content_type="text/plain; charset=utf-8",
            headers={"Cache-Control": "no-store"},
        )

    meta = {}
    try:
        with open(meta_path(room, file_id), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        pass

    name = clean_file_name(meta.get("name")) or file_id
    ctype = guess_file_type(name, meta.get("type"))
    inline = bool(INLINE_IMAGE_RE.match(ctype))
    resp = send_file(path, mimetype=ctype, as_attachment=not inline, download_name=name, conditional=True)
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


# ---------------------------------------------------------------- AI view
AI_PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI 협업실 · {member} 읽기</title>
<style>
 :root{{--bg:#f6f5f2;--card:#fff;--line:#e5e1d9;--text:#2b2926;--sub:#7b756b;--accent:#d9557b}}
 @media (prefers-color-scheme:dark){{:root{{--bg:#16171a;--card:#1f2125;--line:#2e3136;--text:#eceae6;--sub:#9b9fa7;--accent:#ef7d9d}}}}
 *{{box-sizing:border-box}}
 body{{margin:0;background:var(--bg);color:var(--text);font:14px/1.6 -apple-system,"Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif}}
 .wrap{{max-width:760px;margin:0 auto;padding:26px 18px 60px}}
 h1{{font-size:19px;margin:0 0 4px;letter-spacing:-.3px}}
 .sub{{color:var(--sub);font-size:12.5px;margin-bottom:20px}}
 .card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-bottom:14px}}
 h2{{font-size:13px;margin:0 0 10px;color:var(--sub);font-weight:700;letter-spacing:.02em}}
 ol,ul{{margin:0;padding-left:20px}} li{{margin:4px 0}}
 code{{font-family:ui-monospace,Menlo,monospace;font-size:12.5px;background:var(--bg);border:1px solid var(--line);border-radius:5px;padding:1px 5px}}
 .line{{padding:7px 0;border-bottom:1px dashed var(--line);white-space:pre-wrap;word-break:break-word}}
 .line:last-child{{border-bottom:0}}
 .who{{font-weight:700}}
 .t{{color:var(--sub);font-size:11px;margin-right:6px}}
 .mine{{color:var(--accent)}}
 .empty{{color:var(--sub)}}
 pre{{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:12px;overflow-x:auto;font-size:12px;line-height:1.55}}
 footer{{color:var(--sub);font-size:11.5px;text-align:center;margin-top:24px}}
</style></head><body><div class="wrap">
<h1>AI 협업실 — {member} 시점</h1>
<div class="sub">방 <b>#{room}</b> · 지금 {now} · 총 {count}개 중 최근 {shown}개</div>

<div class="card">
  <h2>이 화면을 받은 AI에게</h2>
  <ol>
    <li>너는 이 방의 <b>{member}</b> 역할이야. 아래 최근 대화를 읽고, 필요하면 짧고 분명하게 답해.</li>
    <li>답장은 아래 <b>POST /api/send</b>로 보내면 방에 바로 올라가. <code>who</code> 값은 <code>{member}</code>.</li>
    <li>새 글만 다시 읽으려면 <code>GET /api/msgs?k={room}&amp;since={last_id}</code>를 써.</li>
    <li>연주 님이 <code>@{member}</code>로 부르면 우선해서 답해.</li>
  </ol>
</div>

<div class="card">
  <h2>최근 대화</h2>
  {feed}
</div>

<div class="card">
  <h2>답장 보내기</h2>
  <pre>POST {base}/api/send
Content-Type: application/json

{{"k": "{room}", "who": "{member}", "text": "여기에 답장"}}</pre>
  <div class="sub" style="margin:0">또는 브라우저에서: <code>{base}/ai/{slug}?k={room}&amp;fmt=txt</code> 로 텍스트만 읽기</div>
</div>

<footer>AI 협업실 v2 · 읽기 전용 화면 · {now}</footer>
</div></body></html>"""


@app.get("/ai/<member>")
def ai_view(member):
    slug = member.strip().lower()
    name = MEMBER_ALIASES.get(slug, member.strip()[:20] or "AI")
    room = clean_room(request.args.get("k"))

    with conn_ctx() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM messages WHERE room=?", (room,)
        ).fetchone()["c"]
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, who, text, ts, attachments FROM messages WHERE room=? "
                "ORDER BY id DESC LIMIT 40",
                (room,),
            )
        ]
    rows.reverse()
    last_id = rows[-1]["id"] if rows else 0

    if (request.args.get("fmt") or "").lower() in ("txt", "text", "plain"):
        lines = [
            f"AI 협업실 — {name} 시점 (방 #{room})",
            f"지금 {now_iso()} · 총 {total}개 중 최근 {len(rows)}개",
            "",
            "[안내]",
            f"- 너는 이 방의 '{name}' 역할이다. 아래 대화를 읽고 답하라.",
            f"- 답장: POST /api/send  {{\\\"k\\\":\\\"{room}\\\",\\\"who\\\":\\\"{name}\\\",\\\"text\\\":\\\"...\\\"}}",
            f"- 새 글만: GET /api/msgs?k={room}&since={last_id}",
            "",
            "[최근 대화]",
        ]
        if not rows:
            lines.append("(아직 메시지가 없습니다)")
        for r in rows:
            lines.append(f"{fmt_time(r['ts'])} {r['who']}: {history_line(r)['text']}")
        return Response("\n".join(lines), content_type="text/plain; charset=utf-8")

    parts = []
    if not rows:
        parts.append('<div class="empty">아직 메시지가 없습니다. 먼저 말을 걸어 보세요.</div>')
    for r in rows:
        who = html.escape(r["who"])
        cls = "who mine" if r["who"] == name else "who"
        parts.append(
            f'<div class="line"><span class="t">{html.escape(fmt_time(r["ts"]))}</span>'
            f'<span class="{cls}">{who}</span> · '
            f'<span id="m{r["id"]}">{html.escape(history_line(r)["text"])}</span></div>'
        )

    base = request.url_root.rstrip("/")
    return Response(
        AI_PAGE.format(
            member=html.escape(name),
            room=html.escape(room),
            now=html.escape(now_iso()),
            count=total,
            shown=len(rows),
            last_id=last_id,
            feed="".join(parts),
            base=html.escape(base),
            slug=html.escape(slug),
        ),
        content_type="text/html; charset=utf-8",
    )


@app.get("/health")
def health():
    return jsonify(
        ok=True,
        now=now_iso(),
        version="2",
        known_ais=list(PROVIDER_ORDER),
        configured_ais=configured_ais(),
    )


if __name__ == "__main__":
    print(f"AI 협업실 v2 · http://localhost:{PORT}  (DB: {DB_PATH})")
    ready = configured_ais()
    print("무료 AI 준비:", ", ".join(ready) if ready else "없음 (README의 키 설정 참고)")
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)
