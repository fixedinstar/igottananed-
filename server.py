#!/usr/bin/env python3
"""AI 협업실 v1 — 로컬/Render에서 바로 돌아가는 Flask + SQLite 서버.

실행:
    python3 server.py                 # http://localhost:8000
    PORT=3000 python3 server.py
"""
import datetime
import html
import os
import sqlite3

from flask import Flask, Response, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "room.db"))
PORT = int(os.environ.get("PORT", "8000"))
DEFAULT_ROOM = os.environ.get("DEFAULT_ROOM", "main")
MAX_TEXT = 8000

BASE_MEMBERS = ["연주", "피클", "챗GPT", "클로드", "제미나이"]
MEMBER_ALIASES = {
    "pickle": "피클", "피클": "피클",
    "chatgpt": "챗GPT", "gpt": "챗GPT", "챗gpt": "챗GPT",
    "claude": "클로드", "클로드": "클로드",
    "gemini": "제미나이", "제미나이": "제미나이",
    "yeonju": "연주", "연주": "연주",
}

app = Flask(__name__, static_folder=os.path.join(BASE_DIR, "public"), static_url_path="")


# ---------------------------------------------------------------- storage
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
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


def members_of(conn, room):
    rows = conn.execute(
        "SELECT DISTINCT who FROM messages WHERE room=? ORDER BY who", (room,)
    ).fetchall()
    seen = list(dict.fromkeys(BASE_MEMBERS + [r["who"] for r in rows]))
    return seen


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

    with db() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, who, text, ts FROM messages "
                "WHERE room=? AND id>? ORDER BY id ASC LIMIT 300",
                (room, since),
            )
        ]
        members = members_of(conn, room)

    return jsonify(ok=True, room=room, members=members, msgs=rows, now=now_iso())


@app.post("/api/send")
def api_send():
    data = request.get_json(silent=True) or request.form or {}
    room = clean_room(data.get("k"))
    who = (str(data.get("who") or "연주")).strip()[:32] or "연주"
    text = str(data.get("text") or "").strip()

    if not text:
        return jsonify(ok=False, error="text is required"), 400
    text = text[:MAX_TEXT]

    ts = now_iso()
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO messages(room, who, text, ts) VALUES (?, ?, ?, ?)",
            (room, who, text, ts),
        )
        mid = cur.lastrowid

    return jsonify(ok=True, msg={"id": mid, "who": who, "text": text, "ts": ts})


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

<footer>AI 협업실 v1 · 읽기 전용 화면 · {now}</footer>
</div></body></html>"""


@app.get("/ai/<member>")
def ai_view(member):
    slug = member.strip().lower()
    name = MEMBER_ALIASES.get(slug, member.strip()[:20] or "AI")
    room = clean_room(request.args.get("k"))

    with db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM messages WHERE room=?", (room,)
        ).fetchone()["c"]
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, who, text, ts FROM messages WHERE room=? "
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
            f"- 답장: POST /api/send  {{\"k\":\"{room}\",\"who\":\"{name}\",\"text\":\"...\"}}",
            f"- 새 글만: GET /api/msgs?k={room}&since={last_id}",
            "",
            "[최근 대화]",
        ]
        if not rows:
            lines.append("(아직 메시지가 없습니다)")
        for r in rows:
            lines.append(f"{fmt_time(r['ts'])} {r['who']}: {r['text']}")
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
            f'<span id="m{r["id"]}">{html.escape(r["text"])}</span></div>'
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
    return jsonify(ok=True, now=now_iso())


if __name__ == "__main__":
    print(f"AI 협업실 v1 · http://localhost:{PORT}  (DB: {DB_PATH})")
    app.run(host="0.0.0.0", port=PORT, debug=False)
