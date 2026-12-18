/**
 * AI 협업실 v2 — Cloudflare Workers 백엔드
 *
 * KV 바인딩: ROOM_KV (wrangler.toml 에서 설정)
 * 정적 파일: ./public (Workers Assets)
 *
 * 무료 AI 4종 @멘션 자동 응답 (시크릿으로 키를 넣으면 켜짐)
 *   wrangler secret put GEMINI_API_KEY        → @제미나이
 *   wrangler secret put OPENROUTER_API_KEY    → @오픈라우터
 *   wrangler secret put COHERE_API_KEY        → @코히어 (Cohere Trial 키, 월 1,000회 무료)
 *   wrangler.toml [ai] binding = "AI"          → @클라우드플레어 (Cloudflare Workers AI, 바인딩만 있으면 켜짐)
 *   @다같이 / @all → 설정된 AI 전부
 *
 * 2026-12-04: Cohere(@코히어)와 Cloudflare Workers AI(@클라우드플레어)를 방에 추가했다.
 *   Cohere 는 v2 Chat API(POST https://api.cohere.com/v2/chat, Authorization: Bearer).
 *   기본 모델 command-a-03-2025(Trial 20회/분) → 404/429/5xx/타임아웃이면 command-r7b-12-2024 로 한 번 더.
 *   Workers AI 는 시크릿이 아니라 wrangler [ai] 바인딩(env.AI)으로 켜진다.
 *   기본 모델 @cf/meta/llama-3.3-70b-instruct-fp8-fast, 응답은 {response:"..."} 또는 choices[0].message.content.
 *
 * 2026-12-04: @클플 이름을 @클라우드플레어로 바꿨다(연주 님 요청).
 *   @클플·@클웨·@클페·@workersai 는 그대로 별칭으로 인식되고,
 *   예전 이름 '클플'로 남은 대화는 RETIRED_MEMBERS 로 참여자 목록에서 빠진다.
 *
 * 2026-12-04: @태그 없이 말해도 제미나이·오픈라우터가 함께 답한다(태그를 풀어 달라는 요청).
 *   @멘션이 하나라도 있으면 예전처럼 지목된 AI만 답하고, AI가 쓴 메시지는 부르지 않는다.
 * 2026-12-04: Groq(@그록)과 GitHub Models(@깃허브)를 방에서 정리하고
 *   무료 AI 2종(제미나이·오픈라우터)만 남겼다. GitHub Models 는 2026-07-30
 *   전 고객 대상 완전 종료됐고, Groq 은 키를 쓰지 않아 자리만 차지했다.
 *   OpenRouter(:free 모델, 카드 등록 없이 무료) 기본 모델 google/gemma-4-26b-a4b-it:free
 *   → 14초 안에 답이 없거나(타임아웃) HTTP 오류면 openrouter/free 로 한 번 더(14초) 시도.
 *   2026-12-04: 31B(30.7B dense, 응답이 느려 25초 타임아웃 빈발) → 26B A4B
 *   (MoE, 토큰당 3.8B만 활성 → 훨씬 빠르고 한국어 품질은 거의 같음)로 교체.
 *   모델을 바꾸려면 일반 변수 OPENROUTER_MODEL 을 지정한다(예: nvidia/nemotron-3.5-lightning:free).
 *
 * 2026-12-06: 사진·파일 첨부를 붙였다.
 *   POST /api/upload  → JSON({k,name,type,data(base64|dataURL)}) 또는 multipart/form-data(file)
 *                       파일은 ROOM_KV 에 file:{room}:{fileId} 로 저장(최대 5MB, 90일 보관)
 *                       응답 {ok:true, file:{id,name,type,size,url}}
 *   GET  /api/file?k=&id= → 원본 바이트. 이미지는 inline, 그 밖의 파일은 attachment 로 내려준다.
 *   POST /api/send 에 attachments 배열을 실을 수 있고, 첨부만 있고 글이 비어도 보낼 수 있다.
 *   AI 호출 때는 프롬프트에 [첨부: 파일이름] 한 줄을 덧붙인다(내용은 AI가 직접 볼 수 없음).
 *
 * 2026-12-07: 서버 쪽 호출 제한은 두지 않고(대화량이 많지 않다고 판단),
 *   대신 각 AI가 공급사 무료 한도(HTTP 429·RESOURCE_EXHAUSTED·뉴런 소진 등)에 걸려
 *   답하지 못할 때 자기 이름으로 마지막 안내를 남긴다 — 사람 말투로, 언제 다시 부르면 되는지와 함께.
 *   한도가 아닌 오류(키·네트워크·타임아웃)는 예전처럼 원인 문구를 남긴다.
 *   또 한도로 빠졌다 돌아온 AI는 자기가 마지막으로 말한 시점부터의 대화를 다시 읽고 답한다
 *   (historyFor — 안전 상한 100개·20,000자 안에서, 넘는 앞부분은 생략 안내를 붙임).
 *
 * 2026-12-07: 메시지 수정(연주 님 요청 "메세지 수정 되게끔 고쳐놔").
 *   POST /api/edit {k,id,who,text} → 내가 쓴 글(msg.who === who)의 글만 바꾼다.
 *     첨부는 그대로 두고, edited_at·edited_rev 를 남기며 방의 erev(수정 번호)를 1 올린다.
 *     수정은 AI를 부르지 않는다(글자만 고치는 일이라 재호출·무한 루프가 없다).
 *   GET /api/msgs?k=&since=&esince= → 새 글(msgs)과 함께, esince 이후에 고쳐진 글(edits)과
 *     지금 수정 번호(erev)를 준다. 화면은 3초 폴링에서 이 둘만 받아 지난 말풍선 글자만 바꾼다
 *     (전체를 다시 받지 않아 가볍고, 스크롤·읽던 위치가 그대로).
 *
 * 2026-12-12: 아침 인사 규칙 제거(연주 님 요청 "협업실 애들 인사문구 없애줘. 세팅값 없게 해.").
 *   2026-12-07 에 넣었던 인사 프롬프트 지시와, 인사 여부를 따지던 상태(한국 시간 8시·오늘 말했는지)를
 *   모두 뺐다. 이제 답은 SYSTEM_PROMPT 만으로 만들고, /health 에도 인사 세팅을 싣지 않는다.
 *
 * 2026-12-07: 메시지 삭제(연주 님 요청 "삭제버튼도 넣어주고").
 *   POST /api/delete {k,id,who} → 쓴 사람(msg.who === who) 또는 방 주인(연주)이 지울 수 있다.
 *     방의 drev(삭제 번호)를 1 올리고, 지운 글은 deleted 목록(id·drev)에 남긴다.
 *     첨부 파일도 KV 에서 함께 지운다(실패해도 삭제는 그대로).
 *   GET /api/msgs?k=&since=&esince=&dsince= → dsince 이후에 지워진 글(deleted)과 지금 삭제 번호(drev)를
 *     함께 준다. 화면은 3초 폴링에서 그 목록을 받아 다른 탭·폰에서도 새로고침 없이 말풍선을 지운다.
 */

const BASE_MEMBERS = ["연주", "피클", "제미나이", "오픈라우터", "코히어", "클라우드플레어"];
// 배포 확인용 — /health 의 build 값으로 지금 어느 코드가 살아 있는지 본다.
const BUILD = "2026-12-18-notice-log";
const BOT_NAMES = new Set([
  "피클", "챗GPT", "클로드", "제미나이", "오픈라우터", "코히어", "클라우드플레어", "클플", "깃허브", "그록",
]);
// 방을 떠났거나 이름이 바뀐 AI — 예전 대화 기록에 남아 있어도 참여자 목록에는 다시 올리지 않는다.
// '클플'은 2026-12-04 '클라우드플레어'로 이름을 바꾸기 전의 이름이다.
const RETIRED_MEMBERS = new Set(["그록", "깃허브", "클플"]);
const MAX_MSGS = 400;
// 지운 글 표시(tombstone)를 몇 개까지 남길지 — 폴링이 놓친 화면도 이만큼은 따라잡는다.
const MAX_DELETED = 200;
// 방 주인 — 자기 글뿐 아니라 아무 글이나 지울 수 있다(연주 님 요청).
const ROOM_OWNER = "연주";
const MAX_TEXT = 8000;
const REPLY_MAX = 2000;
const CONTEXT_LIMIT = 15;
// 한 AI가 한 번에 읽는 대화의 안전 상한 — 무료 모델의 요청 크기와 타임아웃을 넘기지 않게.
// 빠진 시점이 이보다 앞이면 그 이전은 생략하고, 생략했다는 안내를 앞에 붙인다.
const HISTORY_MAX_MSGS = 100;
const HISTORY_MAX_CHARS = 20000;
// 첨부 — 무료 KV(1GB)와 폰 업로드 속도를 같이 생각한 값
const MAX_FILE_BYTES = 5 * 1024 * 1024;          // 첨부 하나 최대 5MB
const MAX_ATTACHMENTS = 6;                       // 메시지 하나에 붙일 수 있는 첨부 수
const FILE_TTL_SECONDS = 60 * 60 * 24 * 90;      // 90일 뒤 자동 삭제(오래된 사진이 저장소를 채우지 않게)
// 브라우저가 그대로 보여 줄 수 있는 이미지 — svg 는 스크립트가 들어갈 수 있어 inline 에서 뺀다
const INLINE_IMAGE_RE = /^image\/(png|jpe?g|gif|webp|bmp|avif|heic|heif)$/i;

const ALIASES = {
  pickle: "피클", "피클": "피클",
  chatgpt: "챗GPT", gpt: "챗GPT",
  claude: "클로드", "클로드": "클로드",
  gemini: "제미나이", "제미나이": "제미나이",
  openrouter: "오픈라우터", "오픈라우터": "오픈라우터", "오픈": "오픈라우터",
  cohere: "코히어", "코히어": "코히어",
  workersai: "클라우드플레어", "workers-ai": "클라우드플레어", "클라우드플레어": "클라우드플레어", "클웨": "클라우드플레어", "클페": "클라우드플레어", "클플": "클라우드플레어",
  github: "깃허브", "깃허브": "깃허브", // 예전 /ai/github 링크 호환(읽기 전용 화면)
  yeonju: "연주", "연주": "연주",
};

const PROVIDER_ORDER = ["제미나이", "오픈라우터", "코히어", "클라우드플레어"];
// @멘션이 하나도 없는 사람 메시지에 자동으로 답하는 AI (2026-12-04 "태그 풀어줘")
// 이 중 실제로 켜진(키·바인딩이 있는) AI만 답한다 — 꺼진 AI는 태그 없는 호출에서 조용히 건너뛴다.
const DEFAULT_AIS = ["제미나이", "오픈라우터", "코히어", "클라우드플레어"];

// OpenRouter — OpenAI 호환이라 /chat/completions 를 그대로 쓴다. 무료 모델만 쓴다.
const OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions";
// Cohere v2 Chat — Authorization: Bearer <trial key>. 응답 본문: message.content[{type:"text",text}].
const COHERE_CHAT_URL = "https://api.cohere.com/v2/chat";
const SITE_URL = "https://igottanamed.fixedinstar.workers.dev";
const SITE_TITLE = "AI Collab Room";
// 한 모델당 기다리는 시간. 기본 14초 + 폴백 14초 = 최대 28초 안에 답이나 오류를 남긴다.
const OPENROUTER_TIMEOUT_MS = 14000;
const GEMINI_TIMEOUT_MS = 25000;
const COHERE_TIMEOUT_MS = 18000;
// Workers AI 는 AbortSignal 을 받지 않아 Promise.race 로 시간을 끊는다.
const WORKERS_AI_TIMEOUT_MS = 20000;
const WORKERS_AI_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast";

const PROVIDERS = {
  "제미나이": {
    aliases: ["제미나이", "gemini"],
    keyEnv: "GEMINI_API_KEY",
    // 대시보드에 'Gemini' 이름으로 저장된 시크릿도 인정 (공식 이름은 GEMINI_API_KEY)
    altKeyEnvs: ["Gemini"],
    modelEnv: "GEMINI_MODEL",
    defaultModel: "gemini-3.5-flash-lite",
    label: "Google Gemini",
    where: "https://aistudio.google.com/apikey",
  },
  "오픈라우터": {
    aliases: ["오픈라우터", "오픈", "openrouter"],
    keyEnv: "OPENROUTER_API_KEY",
    // 대시보드에 'OpenRouter'·'OPENROUTER' 등 다른 이름으로 저장돼도 인정
    altKeyEnvs: ["OpenRouter", "OPENROUTER", "OpenRouter_API_KEY", "openrouter_api_key"],
    modelEnv: "OPENROUTER_MODEL",
    // 2026-12-04: Gemma 4 26B A4B(MoE, 3.8B 활성) — 한국어 안정적이면서 31B보다 빠름, 262K 문맥
    defaultModel: "google/gemma-4-26b-a4b-it:free",
    // 타임아웃·모델 없음·한도·과부하면 무료 모델 자동 라우터로 한 번 더 시도
    fallbackModel: "openrouter/free",
    label: "OpenRouter (무료)",
    where: "https://openrouter.ai/keys",
  },
  "코히어": {
    aliases: ["코히어", "cohere"],
    keyEnv: "COHERE_API_KEY",
    // 대시보드에 'Cohere'·'COHERE' 이름으로 저장해도 인정
    altKeyEnvs: ["Cohere", "COHERE", "Cohere_API_KEY", "cohere_api_key"],
    modelEnv: "COHERE_MODEL",
    // Trial 키로도 20회/분 · 월 1,000회 부를 수 있는 Command A(256K 문맥).
    // 더 새 모델(Command A+ command-a-plus-05-2026)도 Trial 지원 — COHERE_MODEL 로 바꾼다.
    defaultModel: "command-a-03-2025",
    // 404(모델 없음)·429(한도)·5xx·타임아웃이면 가벼운 R7B 로 한 번 더
    fallbackModel: "command-r7b-12-2024",
    label: "Cohere Command A",
    where: "https://dashboard.cohere.com/api-keys",
  },
  "클라우드플레어": {
    aliases: ["클라우드플레어", "클플", "클웨", "클페", "workersai", "workers-ai", "cloudflare"],
    // 시크릿이 아니라 wrangler [ai] 바인딩으로 켜진다. env.AI 가 있으면 설정된 것.
    binding: "AI",
    modelEnv: "WORKERS_AI_MODEL",
    defaultModel: WORKERS_AI_MODEL,
    label: "Cloudflare Workers AI",
    where: "https://dash.cloudflare.com/?to=/:account/workers-ai",
  },
};

// 2026-12-12 연주 님: "협업실 대답할 때 문장을 붙여서 대답하니 읽기 불편해. 내용에 맞게 문단을 나누거나
//   줄바꿈 및 엔터가 필요해." — 한 덩어리로 붙이지 말고 내용에 맞게 문단·빈 줄로 나눠 쓰라고 지시한다.
//   (핵심 기조는 그대로: 한국어, 6문장 이내.) 화면 말풍선은 white-space:pre-wrap 이라 줄바꿈이 그대로 보인다.
const SYSTEM_PROMPT =
  "너는 AI 협업실의 {name}이야. 최근 대화를 보고 핵심만 간결하게, 한국어로 6문장 이내로 답해. " +
  "문장을 한 덩어리로 이어 붙이지 말고, 내용과 주제가 바뀌는 곳에서 문단을 나눠 써. " +
  "문단 사이에는 빈 줄(엔터 두 번)을 넣고, 한 문단은 1~2문장으로 짧게. " +
  "나열할 것이 있으면 항목마다 새 줄에 '• '를 붙여 적어. 문장마다 줄을 바꾸지는 마. " +
  "굵게(**)·제목(#) 같은 마크다운 기호는 쓰지 말고 줄바꿈만으로 읽기 좋게 정리해. " +
  "짧게 답할 일이면 한두 문단이면 충분해.";

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const path = url.pathname;

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors() });
    }

    try {
      if (path === "/api/msgs" && request.method === "GET") return await apiMsgs(url, env);
      if (path === "/api/status" && request.method === "GET") return await apiStatus(url, env);
      if (path === "/api/send" && request.method === "POST") return await apiSend(request, env, ctx);
      if (path === "/api/edit" && request.method === "POST") return await apiEdit(request, env);
      if (path === "/api/delete" && request.method === "POST") return await apiDelete(request, env);
      if (path === "/api/notice/add" && request.method === "POST") return await apiNoticeAdd(request, env);
      if (path === "/api/notice/delete" && request.method === "POST") return await apiNoticeDelete(request, env);
      if (path === "/api/notice/check" && request.method === "POST") return await apiNoticeCheck(request, env, ctx);
      if (path === "/api/logs" && request.method === "GET") return await apiLogs(url, env);
      if (path === "/api/log/add" && request.method === "POST") return await apiLogAdd(request, env);
      if (path === "/api/upload" && request.method === "POST") return await apiUpload(request, env);
      if (path === "/api/file" && request.method === "GET") return await apiFile(request, env);
      if (path === "/health") {
        return json({
          ok: true,
          now: nowIso(),
          version: "2",
          build: BUILD,
          known_ais: PROVIDER_ORDER.slice(),
          configured_ais: configuredAis(env),
          max_file_bytes: MAX_FILE_BYTES,
          max_attachments: MAX_ATTACHMENTS,
          edit: true,
          delete: true,
          notice: true,
        });
      }
      if (path.startsWith("/ai/") && request.method === "GET") return await aiView(url, env, path.slice(4));
    } catch (err) {
      return json({ ok: false, error: String(err && err.message ? err.message : err) }, 500);
    }

    // 정적 파일(public/index.html 등)은 Assets 바인딩이 처리
    return env.ASSETS.fetch(request);
  },

  async scheduled(event, env, ctx) {
    ctx.waitUntil(runNoticeCheck(env, "main", false));
  },
};

/* ------------------------------------------------ helpers */
function cors() {
  return {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  };
}

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...cors() },
  });
}

function nowIso() {
  return new Date().toISOString();
}

function fmtTime(iso) {
  try {
    return new Date(iso).toLocaleString("ko-KR", {
      timeZone: "Asia/Seoul",
      hour: "numeric",
      minute: "2-digit",
    });
  } catch (e) {
    return iso;
  }
}

function cleanRoom(v) {
  const s = String(v || "main").trim().slice(0, 64);
  return s || "main";
}

function esc(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function readRoom(env, k) {
  const raw = await env.ROOM_KV.get(`room:${k}`, "json");
  if (!raw || !Array.isArray(raw.msgs)) return { seq: 0, msgs: [] };
  return raw;
}

async function writeRoom(env, k, room) {
  await env.ROOM_KV.put(`room:${k}`, JSON.stringify(room));
}

/** 메시지 여러 개를 한 번에 덧붙인다 (쓰기 횟수·경합 최소화). */
async function appendMessages(env, k, entries) {
  const room = await readRoom(env, k);
  const saved = [];
  entries.forEach((e) => {
    const msg = {
      id: (room.seq || 0) + 1,
      who: String(e.who || "연주").slice(0, 32),
      text: String(e.text || "").slice(0, MAX_TEXT),
      ts: nowIso(),
    };
    if (Array.isArray(e.attachments) && e.attachments.length) msg.attachments = e.attachments;
    room.seq = msg.id;
    room.msgs.push(msg);
    saved.push(msg);
  });
  if (room.msgs.length > MAX_MSGS) room.msgs = room.msgs.slice(-MAX_MSGS);
  await writeRoom(env, k, room);
  return saved;
}

/* ------------------------------------------------ 첨부 파일 */
const TYPE_BY_EXT = {
  png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", gif: "image/gif",
  webp: "image/webp", heic: "image/heic", heif: "image/heif", bmp: "image/bmp",
  avif: "image/avif", svg: "image/svg+xml",
  pdf: "application/pdf", txt: "text/plain", md: "text/markdown", csv: "text/csv",
  json: "application/json", zip: "application/zip",
  hwp: "application/x-hwp", hwpx: "application/hwp+zip",
  doc: "application/msword",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xls: "application/vnd.ms-excel",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  ppt: "application/vnd.ms-powerpoint",
  pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  mp3: "audio/mpeg", m4a: "audio/mp4", mp4: "video/mp4", mov: "video/quicktime",
};

function cleanFileName(v) {
  const s = String(v || "")
    .replace(/[\r\n\t]/g, " ")
    .split(/[\\/]/)
    .pop()
    .replace(/[\u0000-\u001f\u007f]/g, "")
    .trim();
  return s.slice(0, 120);
}

function guessType(name) {
  const m = /\.([0-9A-Za-z]{1,6})$/.exec(String(name || ""));
  const ext = m ? m[1].toLowerCase() : "";
  return TYPE_BY_EXT[ext] || "application/octet-stream";
}

function cleanType(v) {
  const t = String(v || "").split(";")[0].trim().slice(0, 100);
  return /^[0-9A-Za-z.+-]+\/[0-9A-Za-z.+-]+$/.test(t) ? t : "application/octet-stream";
}

function cleanFileId(v) {
  return String(v || "").replace(/[^0-9A-Za-z_-]/g, "").slice(0, 64);
}

function fileKey(k, id) {
  return `file:${k}:${id}`;
}

function fileUrl(k, id) {
  return `/api/file?k=${encodeURIComponent(k)}&id=${encodeURIComponent(id)}`;
}

function newFileId() {
  try {
    if (typeof crypto !== "undefined" && crypto && typeof crypto.randomUUID === "function") {
      return crypto.randomUUID().replace(/-/g, "");
    }
    if (typeof crypto !== "undefined" && crypto && typeof crypto.getRandomValues === "function") {
      const a = new Uint8Array(12);
      crypto.getRandomValues(a);
      let out = "";
      for (let i = 0; i < a.length; i++) out += a[i].toString(16).padStart(2, "0");
      return out;
    }
  } catch (e) {
    /* 아래 임시 방식으로 */
  }
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
}

function b64ToBytes(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

/** 첨부 메타 배열을 정리한다. id 모양이 틀린 항목은 버리고, url 은 서버가 직접 만든다. */
function cleanAttachments(list, k) {
  if (!Array.isArray(list)) return [];
  const out = [];
  list.slice(0, MAX_ATTACHMENTS).forEach((a) => {
    if (!a || typeof a !== "object") return;
    const rawId = String(a.id || "");
    const id = cleanFileId(rawId);
    // 정리한 id 가 원본과 다르거나 너무 짧으면 잘못된 id 로 본다(경로·특수문자 섞임 차단).
    if (!id || id !== rawId || id.length < 8) return;
    const name = cleanFileName(a.name) || id;
    const type = cleanType(a.type || guessType(name));
    const size = Math.max(0, Math.min(MAX_FILE_BYTES, Number(a.size) || 0));
    out.push({ id: id, name: name, type: type, size: size, url: fileUrl(k, id) });
  });
  return out;
}

/** AI 프롬프트에 덧붙는 첨부 한 줄. */
function attachmentNote(attachments) {
  if (!Array.isArray(attachments) || !attachments.length) return "";
  const names = attachments.map((a) => a.name || a.id).join(", ");
  return `[첨부: ${names}]`;
}

/** 글 + 첨부 한 줄을 AI 프롬프트용 텍스트로 만든다(저장은 원문 그대로). */
function withAttachmentNote(text, attachments) {
  const note = attachmentNote(attachments);
  if (!note) return text;
  // AI 는 사진 내용을 직접 볼 수 없어, 본 것처럼 답하지 않도록 한 줄 더 붙인다.
  return (text ? text + "\n\n" : "") + note + "\n(첨부는 파일 이름만 보여요. 사진·파일 내용을 직접 볼 수는 없어요.)";
}

/* ------------------------------------------------ 무료 AI 설정 */
function providerConfig(env, name) {
  const p = PROVIDERS[name];
  if (!p) return null;
  const model = String(env[p.modelEnv] || "").trim() || p.defaultModel;
  // 바인딩으로 켜지는 AI(Cloudflare Workers AI) — env.AI 가 없으면 꺼진 것으로 본다.
  if (p.binding) {
    const binding = env[p.binding];
    if (!binding || typeof binding.run !== "function") return null;
    return { name: name, key: "", model: model, label: p.label, fallback: "", ai: binding };
  }
  let key = String(env[p.keyEnv] || "").trim();
  if (!key && Array.isArray(p.altKeyEnvs)) {
    for (const alt of p.altKeyEnvs) {
      key = String(env[alt] || "").trim();
      if (key) break;
    }
  }
  if (!key) return null;
  return { name: name, key: key, model: model, label: p.label, fallback: p.fallbackModel || "" };
}

function configuredAis(env) {
  return PROVIDER_ORDER.filter((n) => !!providerConfig(env, n));
}

function aiOverview(env) {
  return PROVIDER_ORDER.map((name) => {
    const p = PROVIDERS[name];
    const cfg = providerConfig(env, name);
    return {
      name: name,
      label: p.label,
      env: p.binding ? `env.${p.binding} (wrangler [ai] 바인딩)` : p.keyEnv,
      model: cfg ? cfg.model : p.defaultModel,
      configured: !!cfg,
      where: p.where,
    };
  });
}

function escapeRegExp(s) {
  return String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** 본문에서 @멘션된 AI 목록. @다같이/@all 이면 두 AI 전부. */
function mentionedAis(text) {
  const low = String(text || "").toLowerCase();
  if (new RegExp("@(다같이|all)(?![a-z0-9_])", "i").test(low)) {
    return PROVIDER_ORDER.slice();
  }
  const found = [];
  PROVIDER_ORDER.forEach((name) => {
    const hit = PROVIDERS[name].aliases.some((a) =>
      new RegExp("@" + escapeRegExp(a) + "(?![a-z0-9_])", "i").test(low)
    );
    if (hit) found.push(name);
  });
  return found;
}

/**
 * 본문에 @멘션이 하나라도 있는가.
 * 이름을 몰라도(@모르는이름) 멘션으로 친다 — 주소 속 @(a@b.com)는 멘션이 아니다.
 */
function hasAnyMention(text) {
  return /(^|[^0-9A-Za-z_@])@[0-9A-Za-z가-힣]/.test(String(text || ""));
}

/**
 * 사람 메시지에 답할 AI와, 태그 없이 자동으로 부른 것인지.
 *  - AI가 쓴 메시지 → 아무도 부르지 않는다(무한 루프 방지)
 *  - @멘션이 하나도 없으면 → 제미나이·오픈라우터가 함께 (auto)
 *  - @멘션이 있으면 → 지목된 AI만 (@피클만 부르면 즉시 호출 없음)
 */
function respondersFor(who, text) {
  if (BOT_NAMES.has(who)) return { names: [], auto: false };
  if (!hasAnyMention(text)) return { names: DEFAULT_AIS.slice(), auto: true };
  return { names: mentionedAis(text), auto: false };
}

/* ------------------------------------------------ AI 호출 */
function noteFor(name) {
  const p = PROVIDERS[name];
  if (p && p.binding) {
    return `아직 Cloudflare Workers AI 바인딩(${p.binding})이 없어 답장할 수 없어요.`;
  }
  return `아직 ${PROVIDERS[name].keyEnv}가 설정되지 않아 답장할 수 없어요.`;
}

/* ------------------------------------------------ 읽을 대화 고르기 */
/**
 * 한 AI가 이번에 읽을 대화. 한도로 빠졌다 돌아왔을 때 자기가 빠진 시점부터 다 읽게 한다.
 *  - 자기 마지막 발언이 있으면 거기서부터 끝까지 (단 최소 최근 CONTEXT_LIMIT 개는 보장)
 *  - 한 번도 발언한 적이 없으면 처음부터
 *  - 무료 모델이 감당할 수 있게 HISTORY_MAX_MSGS 개·HISTORY_MAX_CHARS 자 상한을 두고,
 *    넘으면 오래된 것부터 빠뜨리되 앞부분을 생략했다는 안내를 붙인다.
 */
function historyFor(name, all) {
  const n = Array.isArray(all) ? all.length : 0;
  if (!n) return [];
  let last = -1;
  for (let i = n - 1; i >= 0; i--) {
    if (all[i] && all[i].who === name) {
      last = i;
      break;
    }
  }
  let start = last < 0 ? 0 : Math.min(Math.max(0, n - CONTEXT_LIMIT), last);

  let rows = all.slice(start);
  let cut = 0; // 앞에서 몇 개를 생략했는지
  if (rows.length > HISTORY_MAX_MSGS) {
    cut += rows.length - HISTORY_MAX_MSGS;
    rows = rows.slice(-HISTORY_MAX_MSGS);
  }
  let total = 0;
  let keepFrom = 0;
  for (let i = rows.length - 1; i >= 0; i--) {
    const len = String((rows[i] && rows[i].text) || "").length + 12;
    if (total + len > HISTORY_MAX_CHARS && i < rows.length - 1) {
      keepFrom = i + 1;
      break;
    }
    total += len;
  }
  if (keepFrom > 0) {
    cut += keepFrom;
    rows = rows.slice(keepFrom);
  }
  if (cut > 0) {
    rows = [{ who: "(안내)", text: `대화가 길어 앞의 ${cut}개는 생략했어요.` }].concat(rows);
  }
  return rows;
}

function formatNoticesBlock(notices) {
  if (!Array.isArray(notices) || !notices.length) return "";
  const items = notices.map((n, idx) => {
    const who = n.who ? ` (${n.who})` : "";
    return `${idx + 1}. ${n.text}${who}`;
  });
  return `[방 공지사항 (Notice) — 놓치면 안 되는 사항]\n${items.join("\n")}\n\n`;
}

// 2026-12-18 연주 님: "각자의 로그에 남기는 거야. 알지? 보여질 필요없어."
// 공지 체크 결과는 방 대화가 아니라 각 AI의 개인 로그(room.logs[name])에만 쌓이고,
// 그 AI가 답할 때 자기 로그로 다시 읽는다(화면에는 보이지 않는다).
const MAX_LOGS_PER_AI = 30;

function formatMyLogsBlock(name, logs) {
  if (!Array.isArray(logs) || !logs.length) return "";
  const items = logs.slice(-8).map((e) => {
    const day = String((e && e.at) || "").slice(0, 10);
    const kind = e && e.kind === "notice" ? "공지 체크" : "기록";
    return `- ${day ? day + " " : ""}${kind}: ${String((e && e.text) || "").replace(/\s+/g, " ").trim()}`;
  });
  return `[${name}의 내 로그 — 전에 내가 확인하고 남긴 기록]\n${items.join("\n")}\n\n`;
}

function buildPrompt(history, who, text, name, notices, myLogs) {
  const noticeBlock = formatNoticesBlock(notices);
  const logBlock = formatMyLogsBlock(name, myLogs);
  const lines = history.map((m) => `${m.who}: ${m.text}`);
  const convo = lines.length ? lines.join("\n") : "(아직 대화가 없어요)";
  return `${noticeBlock}${logBlock}최근 대화:\n${convo}\n\n새 메시지 — ${who}: ${text}\n\n위 흐름을 이어서 ${name}로서 답해 줘.`;
}

function cleanReply(name, text) {
  let out = String(text || "").trim();
  const prefix = new RegExp("^\\s*\\**\\s*" + escapeRegExp(name) + "\\s*\\**\\s*[:：]\\s*");
  out = out.replace(prefix, "");
  if (out.length > REPLY_MAX) out = out.slice(0, REPLY_MAX).replace(/\s+$/, "") + " …";
  return out;
}

async function postJson(url, payload, headers, timeoutMs = 25000) {
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(headers || {}) },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(timeoutMs),
  });
  const raw = await resp.text();
  if (!resp.ok) {
    const detail = raw.replace(/\s+/g, " ").trim().slice(0, 100);
    throw new Error(`HTTP ${resp.status}${detail ? " · " + detail : ""}`);
  }
  try {
    return JSON.parse(raw);
  } catch (e) {
    throw new Error("응답 형식을 읽지 못했어요");
  }
}

async function askGemini(cfg, system, prompt) {
  let model = cfg.model;
  if (model.indexOf("models/") === 0) model = model.slice("models/".length);
  const data = await postJson(
    `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`,
    {
      systemInstruction: { parts: [{ text: system }] },
      contents: [{ role: "user", parts: [{ text: prompt }] }],
      generationConfig: { temperature: 0.7, maxOutputTokens: 2048 },
    },
    { "x-goog-api-key": cfg.key },
    GEMINI_TIMEOUT_MS
  );
  const cands = data.candidates || [];
  if (!cands.length) {
    const block = (data.promptFeedback || {}).blockReason;
    throw new Error("응답이 비어 있어요" + (block ? "(" + block + ")" : ""));
  }
  const parts = (cands[0].content || {}).parts || [];
  const text = parts
    .map((p) => String(p.text || ""))
    .join("")
    .trim();
  if (!text) throw new Error("응답이 비어 있어요" + (cands[0].finishReason ? "(" + cands[0].finishReason + ")" : ""));
  return text;
}

/** 다음 모델로 한 번 더 시도할 만한 실패인가 (타임아웃·모델 없음·한도·과부하).
 *  타임아웃은 Workers 에서 AbortError/TimeoutError("The operation was aborted due to timeout")로 온다. */
function isRetryableModelError(err) {
  const msg = String((err && err.message) || "");
  const name = String((err && err.name) || "");
  if (/timeout|timed out|aborted|aborterror/i.test(name + " " + msg)) return true;
  if (/^HTTP (400|402|404|408|409|422|429|502|503|504)\b/.test(msg)) return true;
  return /응답이 비어 있어요/.test(msg);
}

/**
 * OpenRouter 무료 모델 호출.
 * 기본 모델이 14초 안에 답하지 않거나(타임아웃) 내려갔거나(404) 한도·과부하(429/5xx)면
 * openrouter/free(무료 자동 라우터)로 14초 더 시도한다. 무료 모델 목록은 자주 바뀌므로
 * 이 예비 경로가 방을 살려 둔다. 키 오류(401/403)는 같은 키로 다시 불러도 소용없어 폴백하지 않는다.
 */
async function askOpenRouter(cfg, system, prompt) {
  const headers = {
    Authorization: `Bearer ${cfg.key}`,
    "HTTP-Referer": SITE_URL,
    "X-Title": SITE_TITLE,
  };
  const models = [cfg.model];
  if (cfg.fallback && cfg.fallback !== cfg.model) models.push(cfg.fallback);

  let lastErr = null;
  for (let i = 0; i < models.length; i++) {
    try {
      const data = await postJson(
        OPENROUTER_URL,
        {
          model: models[i],
          messages: [
            { role: "system", content: system },
            { role: "user", content: prompt },
          ],
          temperature: 0.7,
          // 무료 모델은 추론(reasoning) 토큰을 먼저 쓰는 경우가 있어, 답이 비지 않도록 여유를 둔다
          max_tokens: 2048,
        },
        headers,
        OPENROUTER_TIMEOUT_MS
      );
      // OpenRouter는 상태 200 으로도 error 객체를 돌려줄 때가 있다.
      if (data && data.error) {
        const code = data.error.code || 500;
        const detail = String(data.error.message || "오류").replace(/\s+/g, " ").trim().slice(0, 80);
        throw new Error(`HTTP ${code}${detail ? " · " + detail : ""}`);
      }
      const choices = data.choices || [];
      const text = choices.length ? String((choices[0].message || {}).content || "").trim() : "";
      if (!text) {
        const why = choices.length ? choices[0].finish_reason || "no-content" : "no-choice";
        throw new Error(`응답이 비어 있어요(${why})`);
      }
      return text;
    } catch (err) {
      lastErr = err;
      if (i + 1 >= models.length || !isRetryableModelError(err)) break;
    }
  }
  throw lastErr;
}

/** Cohere v2 Chat 응답에서 텍스트만 꺼낸다. (message.content 는 문자열 또는 [{type:"text",text}]) */
function cohereText(data) {
  const msg = (data && data.message) || {};
  const content = msg.content;
  if (typeof content === "string") return content.trim();
  if (Array.isArray(content)) {
    return content
      .map((b) => (typeof b === "string" ? b : String((b && b.text) || "")))
      .join("")
      .trim();
  }
  return "";
}

/**
 * Cohere v2 Chat 호출.
 * 기본 모델(Command A)이 404(모델 없음)·429(한도)·5xx·타임아웃이면 Command R7B 로 한 번 더 시도한다.
 * 키 오류(401/403)는 같은 키로 다시 불러도 소용없어 폴백하지 않는다.
 */
async function askCohere(cfg, system, prompt) {
  const models = [cfg.model];
  if (cfg.fallback && cfg.fallback !== cfg.model) models.push(cfg.fallback);

  let lastErr = null;
  for (let i = 0; i < models.length; i++) {
    try {
      const data = await postJson(
        COHERE_CHAT_URL,
        {
          model: models[i],
          messages: [
            { role: "system", content: system },
            { role: "user", content: prompt },
          ],
          temperature: 0.7,
          max_tokens: 2048,
        },
        { Authorization: `Bearer ${cfg.key}`, "X-Client-Name": SITE_TITLE },
        COHERE_TIMEOUT_MS
      );
      if (data && data.error) {
        const detail = String(data.error.message || data.error || "오류").replace(/\s+/g, " ").trim().slice(0, 80);
        throw new Error(`HTTP 500 · ${detail}`);
      }
      const text = cohereText(data);
      if (!text) {
        const why = (data && data.finish_reason) || "no-content";
        throw new Error(`응답이 비어 있어요(${why})`);
      }
      return text;
    } catch (err) {
      lastErr = err;
      if (i + 1 >= models.length || !isRetryableModelError(err)) break;
    }
  }
  throw lastErr;
}

/** Workers AI 응답({response} 든 OpenAI 호환 choices 든)에서 텍스트만 꺼낸다. */
function workersAiText(data) {
  if (!data) return "";
  if (typeof data === "string") return data.trim();
  if (typeof data.response === "string") return data.response.trim();
  const choices = data.choices || [];
  if (choices.length) return String((choices[0].message || {}).content || "").trim();
  return "";
}

/** env.AI.run 은 AbortSignal 을 받지 않으므로 Promise.race 로 기다리는 시간을 끊는다. */
function withTimeout(promise, ms) {
  let timer = null;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => {
      const err = new Error("응답 시간 초과");
      err.name = "TimeoutError";
      reject(err);
    }, ms);
  });
  return Promise.race([promise, timeout]).then(
    (v) => {
      clearTimeout(timer);
      return v;
    },
    (e) => {
      clearTimeout(timer);
      throw e;
    }
  );
}

/**
 * Cloudflare Workers AI 호출 (바인딩 env.AI).
 * 무료 플랜에 하루 뉴런 한도가 있고, 별도 키가 필요 없다. 모델은 WORKERS_AI_MODEL 로 바꾼다.
 */
async function askWorkersAI(cfg, system, prompt) {
  if (!cfg.ai) throw new Error("AI 바인딩이 없어요");
  const data = await withTimeout(
    cfg.ai.run(cfg.model, {
      messages: [
        { role: "system", content: system },
        { role: "user", content: prompt },
      ],
      max_tokens: 2048,
      temperature: 0.7,
    }),
    WORKERS_AI_TIMEOUT_MS
  );
  if (data && data.error) {
    const detail = String(data.error.message || data.error || "오류").replace(/\s+/g, " ").trim().slice(0, 80);
    throw new Error(`HTTP 500 · ${detail}`);
  }
  const text = workersAiText(data);
  if (!text) throw new Error("응답이 비어 있어요");
  return text;
}

const ASKERS = {
  "제미나이": askGemini,
  "오픈라우터": askOpenRouter,
  "코히어": askCohere,
  "클라우드플레어": askWorkersAI,
};

/* ------------------------------------------------ 한도 초과 마지막 인사 */
/**
 * 공급사 무료 한도(HTTP 429·RESOURCE_EXHAUSTED·뉴런 소진 등)로 막혔을 때는
 * 딱딱한 오류 문구 대신 그 AI가 마지막으로 남기는 사람 말투의 안내를 쓴다.
 * 우리 서버에는 호출 제한을 두지 않는다 — 한도는 각 공급사가 정한다(연주 님 요청).
 */
const QUOTA_ERROR_RE =
  /(\bHTTP (402|429)\b|RESOURCE[ _-]?EXHAUSTED|\bquota\b|rate[ _-]?limit|rate[ _-]?limited|too many requests|insufficient[ _-]?(quota|credits?)|out of neurons|neurons|daily limit|monthly limit)/i;
// 원문에서 '분당'인지 '일일·월간'인지 읽히면 언제 다시 부르면 되는지도 그에 맞춰 말한다.
const QUOTA_MONTH_RE = /(per[ _-]?month|monthly)/i;
const QUOTA_DAY_RE = /(per[ _-]?day|daily|per-day|free-models-per-day|neurons|credits?)/i;
const QUOTA_MINUTE_RE = /(per[ _-]?minute|per minute|\bRPM\b|rate[ _-]?limit|too many requests|\bHTTP 429\b)/i;

// 각 AI 성격에 맞춘 마지막 인사. minute=1분 뒤, day=내일(공급사 리셋 시각), month=다음 달, any=언제인지 모를 때.
// 리셋 시각은 각 공급사의 실제 기준을 한국 시간으로 옮겼다.
//   제미나이 무료 일일 한도: 미국 자정(태평양) → 한국 오후 5시
//   오픈라우터 :free 일일 한도·클라우드플레어 뉴런: UTC 자정 → 한국 오전 9시
//   코히어 Trial: 분당 20회 / 월 1,000회(매월 1일)
const QUOTA_SAY = {
  "제미나이": {
    minute: "제미나이 지금 분당 호출 한도에 걸렸어요. 약 1분 뒤에 풀릴 예정이니 그때 다시 뵙겠습니다!",
    day: "오늘 무료 한도를 다 썼어요. 한국 시간 오후 5시쯤(미국 자정 기준) 풀릴 예정이니 그때 다시 뵙겠습니다!",
    month: "이번 달 무료 한도를 다 썼어요. 다음 달에 풀릴 예정이니 그때 다시 뵙겠습니다!",
    any: "오늘 무료 한도를 다 썼어요. 한국 시간 오후 5시쯤(미국 자정 기준) 풀릴 예정이니 그때 다시 뵙겠습니다!",
  },
  "오픈라우터": {
    minute: "오픈라우터 지금 분당 호출 한도에 걸렸어요. 약 1분 뒤에 풀릴 예정이니 그때 다시 뵙겠습니다!",
    day: "오늘 무료 할당량을 다 썼어요. 내일 오전 9시(UTC 자정)에 풀릴 예정이니 그때 다시 뵙겠습니다!",
    month: "이번 달 무료 할당량을 다 썼어요. 다음 달에 풀릴 예정이니 그때 다시 뵙겠습니다!",
    any: "오늘 무료 할당량을 다 썼어요. 내일 오전 9시(UTC 자정)에 풀릴 예정이니 그때 다시 뵙겠습니다!",
  },
  "코히어": {
    // Trial 키의 429 안내문에는 분당 20회와 월 1,000회가 함께 적혀 와서, 어느 쪽인지는 알 수 없다.
    // 한 달을 다 쓴 경우를 먼저 알리고, 분당 한도였을 가능성도 괄호로 짚어 준다.
    minute: "코히어 지금 분당 호출 한도에 걸렸어요. 약 1분 뒤에 풀릴 예정이니 그때 다시 뵙겠습니다!",
    day: "코히어 무료 Trial 한도(월 1,000회)를 다 썼어요. 다음 달 1일에 풀릴 예정이니 그때 다시 뵙겠습니다! (분당 20회 한도였다면 약 1분 뒤에 풀려요.)",
    month: "코히어 무료 Trial 한도(월 1,000회)를 다 썼어요. 다음 달 1일에 풀릴 예정이니 그때 다시 뵙겠습니다! (분당 20회 한도였다면 약 1분 뒤에 풀려요.)",
    any: "코히어 무료 Trial 한도(월 1,000회)를 다 썼어요. 다음 달 1일에 풀릴 예정이니 그때 다시 뵙겠습니다! (분당 20회 한도였다면 약 1분 뒤에 풀려요.)",
  },
  "클라우드플레어": {
    minute: "클라우드플레어 지금 분당 호출 한도에 걸렸어요. 약 1분 뒤에 풀릴 예정이니 그때 다시 뵙겠습니다!",
    day: "오늘 무료 뉴런 한도를 다 썼어요. 내일 오전 9시(UTC 자정)에 풀릴 예정이니 그때 다시 뵙겠습니다!",
    month: "오늘 무료 뉴런 한도를 다 썼어요. 내일 오전 9시(UTC 자정)에 풀릴 예정이니 그때 다시 뵙겠습니다!",
    any: "오늘 무료 뉴런 한도를 다 썼어요. 내일 오전 9시(UTC 자정)에 풀릴 예정이니 그때 다시 뵙겠습니다!",
  },
};

/** 한도 초과로 끝난 실패면 그 AI의 마지막 인사를, 아니면 빈 문자열을 돌려준다. */
function quotaNotice(name, err) {
  const msg = String((err && err.message) || "");
  if (!msg || !QUOTA_ERROR_RE.test(msg)) return "";
  const kind = QUOTA_MONTH_RE.test(msg)
    ? "month"
    : QUOTA_DAY_RE.test(msg)
      ? "day"
      : QUOTA_MINUTE_RE.test(msg)
        ? "minute"
        : "any";
  const said = QUOTA_SAY[name] || {};
  return said[kind] || said.any || `${name} 무료 한도에 걸렸어요. 한도가 풀릴 예정이니 그때 다시 뵙겠습니다!`;
}

function askProvider(env, name, allMsgs, who, text, notices, logs) {
  const cfg = providerConfig(env, name);
  if (!cfg) return Promise.resolve({ who: name, text: noteFor(name) });
  // 인사 지시 없이 기본 프롬프트 그대로 부른다(2026-12-12 인사 규칙 제거).
  const system = SYSTEM_PROMPT.replace("{name}", name);
  // AI 마다 읽을 구간이 다르다 — 자기 마지막 발언 이후를 읽어, 빠졌던 동안의 대화를 따라잡는다.
  const history = historyFor(name, allMsgs);
  const myLogs = logs && typeof logs === "object" ? logs[name] : null;
  const prompt = buildPrompt(history, who, text, name, notices, myLogs);

  const asker = ASKERS[name] || askOpenRouter;
  const task = asker(cfg, system, prompt);

  return task
    .then((reply) => {
      const cleaned = cleanReply(name, reply);
      if (!cleaned) throw new Error("응답이 비어 있어요");
      return { who: name, text: cleaned };
    })
    .catch((err) => {
      // 한도 초과는 그 AI가 마지막 인사를 남기고, 그 밖의 오류(키·네트워크·타임아웃)는 원인을 그대로 적는다.
      const quota = quotaNotice(name, err);
      return {
        who: name,
        text: quota || `${name} 응답을 가져오지 못했어요. (${err && err.message ? err.message : "오류"})`,
      };
    });
}

/** waitUntil 안에서 돌아가는 답장 생성 — 끝나면 한 번에 저장. allMsgs 는 방의 전체 대화. */
async function generateReplies(env, k, who, text, names, allMsgs, notices, logs) {
  const results = await Promise.all(
    names.map((name) => askProvider(env, name, allMsgs, who, text, notices, logs))
  );
  try {
    await appendMessages(env, k, results);
  } catch (e) {
    /* KV 쓰기 실패는 조용히 무시 — 다음 폴링에 영향 없음 */
  }
}

/* ------------------------------------------------ 공지 (Notice) */
const MAX_NOTICES = 50;
const NOTICE_CHECK_INTERVAL_MS = 6 * 24 * 60 * 60 * 1000; // 최소 주 1회(6일 이상 경과 시 실행)

function applyNoticeAdd(room, who, text, msgId, by, at) {
  const cleanText = String(text || "").trim().slice(0, MAX_TEXT);
  if (!cleanText) return { ok: false, code: 400, error: "공지 내용을 입력해 주세요" };
  if (!Array.isArray(room.notices)) room.notices = [];
  const mid = msgId ? Number(msgId) : null;
  if (mid) {
    const existing = room.notices.find((n) => n && Number(n.msg_id) === mid);
    if (existing) {
      return { ok: true, notice: existing, duplicate: true, nrev: Number(room.nrev) || 0 };
    }
  }
  const nseq = (Number(room.nseq) || 0) + 1;
  const nrev = (Number(room.nrev) || 0) + 1;
  const notice = {
    id: nseq,
    text: cleanText,
    who: String(who || "").trim().slice(0, 32) || "연주",
    msg_id: mid,
    by: String(by || "연주").trim().slice(0, 32) || "연주",
    ts: at || nowIso(),
  };
  room.nseq = nseq;
  room.nrev = nrev;
  room.notices.push(notice);
  if (room.notices.length > MAX_NOTICES) room.notices = room.notices.slice(-MAX_NOTICES);
  return { ok: true, notice: notice, duplicate: false, nrev: nrev };
}

function applyNoticeDelete(room, id) {
  const nid = Number(id) || 0;
  if (!nid) return { ok: false, code: 400, error: "id is required" };
  if (!Array.isArray(room.notices)) room.notices = [];
  const idx = room.notices.findIndex((n) => n && Number(n.id) === nid);
  if (idx < 0) return { ok: false, code: 404, error: "그 공지를 찾지 못했어요" };
  room.notices.splice(idx, 1);
  const nrev = (Number(room.nrev) || 0) + 1;
  room.nrev = nrev;
  return { ok: true, id: nid, nrev: nrev };
}

async function runNoticeCheck(env, k, force = false) {
  const room = await readRoom(env, k);
  const notices = Array.isArray(room.notices) ? room.notices : [];
  if (!notices.length) return { ok: true, skipped: "no_notices" };

  if (!force && room.last_notice_check) {
    const lastMs = Date.parse(room.last_notice_check);
    if (Number.isFinite(lastMs) && Date.now() - lastMs < NOTICE_CHECK_INTERVAL_MS) {
      return { ok: true, skipped: "recent", last_notice_check: room.last_notice_check };
    }
  }

  const names = configuredAis(env);
  if (!names.length) return { ok: true, skipped: "no_ais" };

  const noticeBlock = formatNoticesBlock(notices);
  const allLogs = room.logs && typeof room.logs === "object" ? room.logs : {};

  const results = await Promise.all(
    names.map((name) => {
      const cfg = providerConfig(env, name);
      if (!cfg) return Promise.resolve(null);
      const system = SYSTEM_PROMPT.replace("{name}", name);
      const asker = ASKERS[name] || askOpenRouter;
      // 내 로그만 보여 준다 — 남의 로그는 넣지 않는다.
      const checkPrompt =
        `${noticeBlock}${formatMyLogsBlock(name, allLogs[name])}[정기 공지 체크]\n` +
        `등록된 공지사항(Notice)을 다시 확인했어. 놓치지 말아야 할 핵심 사항을 숙지했음을 1~2문장으로 간결하게 적어 줘. ` +
        `이 문장은 방 대화가 아니라 ${name}의 내 로그에만 기록돼.`;
      return asker(cfg, system, checkPrompt)
        .then((reply) => {
          const cleaned = cleanReply(name, reply);
          return cleaned ? { who: name, text: cleaned } : null;
        })
        .catch(() => null);
    })
  );

  const valid = results.filter(Boolean);
  const freshRoom = await readRoom(env, k);
  const at = nowIso();
  if (!freshRoom.logs || typeof freshRoom.logs !== "object" || Array.isArray(freshRoom.logs)) {
    freshRoom.logs = {};
  }
  for (const r of valid) {
    const list = Array.isArray(freshRoom.logs[r.who]) ? freshRoom.logs[r.who] : [];
    list.push({ at: at, kind: "notice", text: r.text });
    freshRoom.logs[r.who] = list.slice(-MAX_LOGS_PER_AI);
  }
  freshRoom.last_notice_check = at;
  await writeRoom(env, k, freshRoom);
  return { ok: true, count: valid.length, last_notice_check: at };
}

/* ------------------------------------------------ 메시지 수정 */
/**
 * 방의 한 메시지 글자를 고친다(첨부·보낸 사람·시각은 그대로).
 *  - 없는 id → 404
 *  - 쓴 사람과 요청한 사람(who)이 다르면 403 — 남의 글은 고치지 않는다
 *  - 글도 첨부도 없으면 400
 *  - 실제로 바뀌었을 때만 room.erev(수정 번호)를 1 올리고 msg.edited_rev 에 남긴다.
 *    화면은 erev/esince 로 "지난 폴링 뒤에 고쳐진 글"만 골라 받는다.
 */
function applyEdit(room, id, who, text, at) {
  const msgs = room && Array.isArray(room.msgs) ? room.msgs : [];
  const msg = msgs.find((m) => Number(m.id) === Number(id));
  if (!msg) return { ok: false, code: 404, error: "그 메시지를 찾지 못했어요" };
  if (String(msg.who) !== String(who || "")) {
    return { ok: false, code: 403, error: "내가 쓴 글만 고칠 수 있어요" };
  }
  const clean = String(text == null ? "" : text).trim().slice(0, MAX_TEXT);
  const hasAttachments = Array.isArray(msg.attachments) && msg.attachments.length > 0;
  if (!clean && !hasAttachments) return { ok: false, code: 400, error: "내용을 비울 수는 없어요" };
  if (clean === String(msg.text || "")) {
    return { ok: true, msg: msg, changed: false, erev: Number(room.erev) || 0 };
  }
  const rev = (Number(room.erev) || 0) + 1;
  msg.text = clean;
  msg.edited_at = at || nowIso();
  msg.edited_rev = rev;
  room.erev = rev;
  return { ok: true, msg: msg, changed: true, erev: rev };
}

/** esince 이후에 고쳐진 글만 추린다(폴링 응답용 — 글자·시각·수정 번호만). */
function editsSince(room, esince) {
  const n = Number(esince) || 0;
  const msgs = room && Array.isArray(room.msgs) ? room.msgs : [];
  return msgs
    .filter((m) => (Number(m.edited_rev) || 0) > n)
    .map((m) => ({ id: m.id, text: m.text, edited_at: m.edited_at, edited_rev: m.edited_rev }));
}

/* ------------------------------------------------ 메시지 삭제 */
/**
 * 방의 한 메시지를 지운다.
 *  - 없는 id → 404
 *  - 쓴 사람(msg.who)과 요청한 사람(who)이 다르면 403 (단, 방 주인 '연주'는 아무 글이나 지울 수 있다)
 *  - 지운 글은 deleted 목록(id·drev·at)에 남겨, 폴링이 dsince 로 "지난 번 이후 지워진 글"을 받는다.
 */
function applyDelete(room, id, who, at) {
  const msgs = room && Array.isArray(room.msgs) ? room.msgs : [];
  const idx = msgs.findIndex((m) => Number(m.id) === Number(id));
  if (idx < 0) return { ok: false, code: 404, error: "그 메시지를 찾지 못했어요" };
  const msg = msgs[idx];
  const requester = String(who || "");
  if (String(msg.who) !== requester && requester !== ROOM_OWNER) {
    return { ok: false, code: 403, error: "내가 쓴 글만 지울 수 있어요" };
  }
  msgs.splice(idx, 1);
  const rev = (Number(room.drev) || 0) + 1;
  room.drev = rev;
  const tomb = { id: Number(msg.id), drev: rev, at: at || nowIso() };
  const kept = (Array.isArray(room.deleted) ? room.deleted : []).filter(
    (x) => x && Number(x.id) !== Number(msg.id)
  );
  kept.push(tomb);
  room.deleted = kept.slice(-MAX_DELETED);
  return { ok: true, msg: msg, id: Number(msg.id), drev: rev };
}

/** dsince 이후에 지워진 글만 추린다(폴링 응답용 — id·삭제 번호만). */
function deletedSince(room, dsince) {
  const n = Number(dsince) || 0;
  const list = room && Array.isArray(room.deleted) ? room.deleted : [];
  return list
    .filter((x) => x && Number(x.drev) > n)
    .map((x) => ({ id: Number(x.id), drev: Number(x.drev) }));
}

/* ------------------------------------------------ API */
async function apiMsgs(url, env) {
  const k = cleanRoom(url.searchParams.get("k"));
  const since = Number(url.searchParams.get("since") || 0) || 0;
  const esince = Number(url.searchParams.get("esince") || 0) || 0;
  const dsince = Number(url.searchParams.get("dsince") || 0) || 0;

  const room = await readRoom(env, k);
  const msgs = room.msgs.filter((m) => m.id > since);
  const members = [...new Set([...BASE_MEMBERS, ...room.msgs.map((m) => m.who)])].filter(
    (n) => !RETIRED_MEMBERS.has(n)
  );
  const erev = Number(room.erev) || 0;
  const drev = Number(room.drev) || 0;
  const nrev = Number(room.nrev) || 0;
  const notices = Array.isArray(room.notices) ? room.notices : [];

  return json({
    ok: true,
    room: k,
    members: members,
    msgs: msgs,
    // 지난 폴링 뒤에 고쳐진 글 — 화면이 말풍선 글자만 바꾼다(전체를 다시 받지 않음).
    edits: editsSince(room, esince),
    erev: erev,
    // 지난 폴링 뒤에 지워진 글 — 화면이 그 말풍선을 지운다(다른 탭·폰도 새로고침 없이).
    deleted: deletedSince(room, dsince),
    drev: drev,
    notices: notices,
    nrev: nrev,
    last_notice_check: room.last_notice_check || null,
    configured_ais: configuredAis(env),
    now: nowIso(),
  });
}

async function apiNoticeAdd(request, env) {
  let data = {};
  try {
    data = await request.json();
  } catch (e) {
    return json({ ok: false, error: "JSON 본문을 읽지 못했어요" }, 400);
  }
  const k = cleanRoom(data.k);
  const room = await readRoom(env, k);
  const res = applyNoticeAdd(room, data.who, data.text, data.msg_id, data.by, nowIso());
  if (!res.ok) return json({ ok: false, error: res.error }, res.code);
  if (!res.duplicate) {
    await writeRoom(env, k, room);
  }
  return json({ ok: true, notice: res.notice, duplicate: res.duplicate, nrev: res.nrev, notices: room.notices || [] });
}

async function apiNoticeDelete(request, env) {
  let data = {};
  try {
    data = await request.json();
  } catch (e) {
    return json({ ok: false, error: "JSON 본문을 읽지 못했어요" }, 400);
  }
  const k = cleanRoom(data.k);
  const room = await readRoom(env, k);
  const res = applyNoticeDelete(room, data.id);
  if (!res.ok) return json({ ok: false, error: res.error }, res.code);
  await writeRoom(env, k, room);
  return json({ ok: true, id: res.id, nrev: res.nrev, notices: room.notices || [] });
}

// 각 AI의 개인 로그(공지 체크 기록 등) — 화면에 보여 주지 않고 확인용으로만 읽는다.
async function apiLogs(url, env) {
  const k = cleanRoom(url.searchParams.get("k"));
  const room = await readRoom(env, k);
  const logs = room.logs && typeof room.logs === "object" && !Array.isArray(room.logs) ? room.logs : {};
  return json({ ok: true, room: k, logs: logs, last_notice_check: room.last_notice_check || null, now: nowIso() });
}

/** POST /api/log/add {k, who, text, kind?} — 한 사람의 개인 로그에 한 줄 쌓는다(방에는 안 보임). */
function applyLogAdd(room, who, text, kind, at) {
  const name = String(who || "").trim().slice(0, 32);
  const clean = String(text || "").trim().slice(0, MAX_TEXT);
  if (!name || !clean) return { ok: false, code: 400, error: "who and text are required" };
  if (!room.logs || typeof room.logs !== "object" || Array.isArray(room.logs)) room.logs = {};
  const list = Array.isArray(room.logs[name]) ? room.logs[name] : [];
  list.push({ at: at || nowIso(), kind: kind === "notice" ? "notice" : "note", text: clean });
  room.logs[name] = list.slice(-MAX_LOGS_PER_AI);
  return { ok: true, who: name, count: room.logs[name].length };
}

async function apiLogAdd(request, env) {
  let data = {};
  try {
    data = await request.json();
  } catch (e) {
    return json({ ok: false, error: "JSON 본문을 읽지 못했어요" }, 400);
  }
  const k = cleanRoom(data.k);
  const room = await readRoom(env, k);
  const res = applyLogAdd(room, data.who, data.text, data.kind, nowIso());
  if (!res.ok) return json({ ok: false, error: res.error }, res.code);
  await writeRoom(env, k, room);
  return json({ ok: true, who: res.who, count: res.count });
}

async function apiNoticeCheck(request, env, ctx) {
  let data = {};
  try {
    data = await request.json();
  } catch (e) {
    data = {};
  }
  const k = cleanRoom(data.k);
  const force = data.force !== false;
  ctx.waitUntil(runNoticeCheck(env, k, force));
  return json({ ok: true, started: true });
}

/**
 * POST /api/edit {k,id,who,text}
 * 글자만 고친다. AI는 부르지 않는다(수정은 재호출도, 무한 루프도 없다).
 */
async function apiEdit(request, env) {
  let data = {};
  try {
    data = await request.json();
  } catch (e) {
    return json({ ok: false, error: "JSON 본문을 읽지 못했어요" }, 400);
  }
  if (!data || typeof data !== "object") return json({ ok: false, error: "JSON 본문을 읽지 못했어요" }, 400);
  const k = cleanRoom(data.k);
  const id = Number(data.id) || 0;
  const who = String(data.who || "").trim().slice(0, 32);
  if (!id) return json({ ok: false, error: "id is required" }, 400);
  if (!who) return json({ ok: false, error: "who is required" }, 400);

  const room = await readRoom(env, k);
  const res = applyEdit(room, id, who, data.text, nowIso());
  if (!res.ok) return json({ ok: false, error: res.error }, res.code);
  if (res.changed) {
    try {
      await writeRoom(env, k, room);
    } catch (e) {
      return json({ ok: false, error: "수정을 저장하지 못했어요" }, 500);
    }
  }
  return json({ ok: true, msg: res.msg, changed: res.changed, erev: res.erev });
}

/**
 * POST /api/delete {k,id,who}
 * 글을 지운다. AI는 부르지 않는다(삭제는 재호출·무한 루프가 없다).
 * 첨부 파일도 KV 에서 지우되, 실패해도 메시지 삭제는 그대로 둔다.
 */
async function apiDelete(request, env) {
  let data = {};
  try {
    data = await request.json();
  } catch (e) {
    return json({ ok: false, error: "JSON 본문을 읽지 못했어요" }, 400);
  }
  if (!data || typeof data !== "object") return json({ ok: false, error: "JSON 본문을 읽지 못했어요" }, 400);
  const k = cleanRoom(data.k);
  const id = Number(data.id) || 0;
  const who = String(data.who || "").trim().slice(0, 32);
  if (!id) return json({ ok: false, error: "id is required" }, 400);
  if (!who) return json({ ok: false, error: "who is required" }, 400);

  const room = await readRoom(env, k);
  const res = applyDelete(room, id, who, nowIso());
  if (!res.ok) return json({ ok: false, error: res.error }, res.code);
  try {
    await writeRoom(env, k, room);
  } catch (e) {
    return json({ ok: false, error: "삭제를 저장하지 못했어요" }, 500);
  }

  // 지운 글의 첨부 파일 정리 — 다른 글이 같은 파일을 쓰지 않으므로 함께 지운다.
  const files = Array.isArray(res.msg && res.msg.attachments) ? res.msg.attachments : [];
  for (const a of files) {
    const fid = cleanFileId(a && a.id);
    if (!fid) continue;
    try {
      await env.ROOM_KV.delete(fileKey(k, fid));
    } catch (e) {
      /* 파일 정리 실패는 삭제 결과에 영향 없음(90일 뒤 스스로 만료) */
    }
  }

  return json({ ok: true, id: res.id, drev: res.drev });
}

async function apiStatus(url, env) {
  const k = cleanRoom(url.searchParams.get("k"));
  return json({
    ok: true,
    room: k,
    version: "2",
    ais: aiOverview(env),
    configured_ais: configuredAis(env),
    now: nowIso(),
  });
}

async function apiSend(request, env, ctx) {
  const ct = request.headers.get("content-type") || "";
  let data = {};
  if (ct.includes("application/json")) {
    data = await request.json().catch(() => ({}));
  } else {
    const form = await request.formData().catch(() => null);
    if (form) data = Object.fromEntries(form.entries());
  }

  const k = cleanRoom(data.k);
  const who = String(data.who || "연주").trim().slice(0, 32) || "연주";
  const text = String(data.text || "").trim().slice(0, MAX_TEXT);
  const attachments = cleanAttachments(data.attachments, k);

  // 글 없이 사진·파일만 보내도 된다(첨부가 있어야 통과).
  if (!text && !attachments.length) return json({ ok: false, error: "text or attachments is required" }, 400);

  // 사람 메시지에만 반응하고, 맥락은 '이 메시지 직전'까지 쓴다.
  // 첨부만 있고 글이 비면 @멘션이 없는 것과 같이 자동 호출 대상이 답한다.
  const asked = respondersFor(who, text);
  const names = asked.names;
  const room = await readRoom(env, k);
  // 방 전체를 넘기고, 어떤 AI가 어디서부터 읽을지는 askProvider 가 AI 별로 정한다
  // (한도로 빠졌다 돌아오면 자기가 빠진 시점부터 다 읽게 — 연주 님 요청).
  // 전송할 글은 아직 저장 전이라 아래 프롬프트에 따로 붙는다.
  const allHistory = names.length
    ? room.msgs.map((m) => ({
        who: m.who,
        text: m.text + (attachmentNote(m.attachments) ? "\n" + attachmentNote(m.attachments) : ""),
      }))
    : [];
  // AI 에게는 글 + [첨부: 이름] 한 줄을 함께 넘긴다(사진 내용 자체는 볼 수 없다).
  const promptText = withAttachmentNote(text, attachments);

  const pending = names.filter((n) => !!providerConfig(env, n));
  // 태그 없이 자동으로 부른 경우에는 키 없는 AI 안내를 남기지 않는다(메시지마다 안내가 쌓이지 않게)
  const noKeyNotes = asked.auto
    ? []
    : names.filter((n) => !providerConfig(env, n)).map((n) => ({ who: n, text: noteFor(n) }));

  const saved = await appendMessages(env, k, [{ who: who, text: text, attachments: attachments }].concat(noKeyNotes));
  const userMsg = saved[0];
  const savedNotices = saved.slice(1);

  const roomNotices = Array.isArray(room.notices) ? room.notices : [];
  const roomLogs = room.logs && typeof room.logs === "object" ? room.logs : {};
  if (pending.length) {
    // 사용자의 전송은 즉시 끝내고, 답장은 화면의 3초 폴링이 가져간다.
    ctx.waitUntil(generateReplies(env, k, who, promptText, pending, allHistory, roomNotices, roomLogs));
  }

  return json({
    ok: true,
    msg: userMsg,
    replies: savedNotices,
    pending: pending,
    mentioned: names,
    auto: asked.auto,
  });
}

/* ------------------------------------------------ 첨부 API */
/**
 * POST /api/upload
 *   JSON  { k, name, type, data }   ← data 는 base64 또는 data:...;base64,...
 *   multipart/form-data             ← k, file
 * 파일은 ROOM_KV 의 file:{room}:{id} 에 바이트 그대로 저장하고, 이름·형식·크기는 metadata 에 둔다.
 * 응답 { ok:true, file:{ id, name, type, size, url } }
 */
async function apiUpload(request, env) {
  const ct = (request.headers.get("content-type") || "").toLowerCase();
  let k = "main";
  let rawName = "";
  let rawType = "";
  let bytes = null;

  try {
    if (ct.indexOf("multipart/form-data") >= 0) {
      const form = await request.formData();
      // k 는 글자 필드여야 한다 — 파일 파트로 오면 방 이름으로 쓰지 않는다.
      const kField = form.get("k");
      k = cleanRoom(typeof kField === "string" ? kField : "");
      const f = form.get("file") || form.get("attachment");
      if (!f || typeof f === "string" || typeof f.arrayBuffer !== "function") {
        return json({ ok: false, error: "file is required" }, 400);
      }
      rawName = f.name || "";
      rawType = f.type || "";
      if (typeof f.size === "number" && f.size > MAX_FILE_BYTES) {
        return json({ ok: false, error: "파일이 너무 커요 (최대 5MB)", max_bytes: MAX_FILE_BYTES }, 413);
      }
      bytes = new Uint8Array(await f.arrayBuffer());
    } else if (ct.indexOf("application/json") >= 0) {
      const data = await request.json().catch(() => null);
      if (!data || typeof data !== "object") return json({ ok: false, error: "JSON 본문을 읽지 못했어요" }, 400);
      k = cleanRoom(data.k);
      rawName = data.name || data.filename || "";
      rawType = data.type || "";
      const b64 = String(data.data || data.base64 || "")
        .replace(/^data:[^,]*,/, "")
        .replace(/\s+/g, "");
      if (!b64) return json({ ok: false, error: "data(base64) is required" }, 400);
      // base64 는 원본의 4/3 크기 — 먼저 문자열 길이로 막아 큰 본문을 디코드하지 않는다.
      if (b64.length > Math.ceil(MAX_FILE_BYTES / 3) * 4 + 32) {
        return json({ ok: false, error: "파일이 너무 커요 (최대 5MB)", max_bytes: MAX_FILE_BYTES }, 413);
      }
      bytes = b64ToBytes(b64);
    } else {
      return json({ ok: false, error: "multipart/form-data 또는 application/json 으로 보내 주세요" }, 415);
    }
  } catch (err) {
    return json({ ok: false, error: "업로드 데이터를 읽지 못했어요" }, 400);
  }

  if (!bytes || !bytes.byteLength) return json({ ok: false, error: "빈 파일은 올릴 수 없어요" }, 400);
  if (bytes.byteLength > MAX_FILE_BYTES) {
    return json({ ok: false, error: "파일이 너무 커요 (최대 5MB)", max_bytes: MAX_FILE_BYTES }, 413);
  }

  const name = cleanFileName(rawName) || "attachment";
  const type = cleanType(rawType || guessType(name));
  const id = newFileId();
  const size = bytes.byteLength;
  const buf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  try {
    await env.ROOM_KV.put(fileKey(k, id), buf, {
      metadata: { name: name, type: type, size: size, ts: nowIso() },
      expirationTtl: FILE_TTL_SECONDS,
    });
  } catch (err) {
    const msg = err && err.message ? err.message : "KV 오류";
    return json({ ok: false, error: "파일을 저장하지 못했어요 (" + msg + ")" }, 500);
  }

  return json({ ok: true, file: { id: id, name: name, type: type, size: size, url: fileUrl(k, id) } });
}

/**
 * GET /api/file?k={room}&id={fileId}
 * 저장한 바이트를 그대로 내려준다. 이미지는 화면에 바로(inline), 그 밖의 파일은 내려받기(attachment).
 * 파일 id 에 방 이름을 묶어 두었으므로 다른 방의 id 로는 꺼낼 수 없다.
 */
async function apiFile(request, env) {
  const url = new URL(request.url);
  const k = cleanRoom(url.searchParams.get("k"));
  const id = cleanFileId(url.searchParams.get("id"));
  if (!id) return json({ ok: false, error: "id is required" }, 400);

  let value = null;
  let meta = null;
  try {
    if (typeof env.ROOM_KV.getWithMetadata === "function") {
      const res = await env.ROOM_KV.getWithMetadata(fileKey(k, id), "arrayBuffer");
      if (res && typeof res === "object" && "value" in res) {
        value = res.value;
        meta = res.metadata;
      } else {
        value = res;
      }
    } else {
      value = await env.ROOM_KV.get(fileKey(k, id), "arrayBuffer");
    }
  } catch (e) {
    value = null;
  }

  if (!value || !value.byteLength) {
    return new Response("파일을 찾을 수 없어요. (보관 기간 90일이 지났거나 삭제된 파일)", {
      status: 404,
      headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store", ...cors() },
    });
  }

  const name = cleanFileName((meta && meta.name) || "") || id;
  const type = cleanType((meta && meta.type) || "application/octet-stream");
  const inline = INLINE_IMAGE_RE.test(type);
  const asciiName = name.replace(/[^\x20-\x7e]/g, "_").replace(/["\\]/g, "_");
  const total = value.byteLength || value.size || 0;

  const baseHeaders = {
    "Content-Type": type,
    "Content-Disposition":
      (inline ? "inline" : "attachment") +
      `; filename="${asciiName}"; filename*=UTF-8''${encodeURIComponent(name)}`,
    // 한 번 올린 파일의 내용은 바뀌지 않는다 — 폰에서 다시 받지 않도록 길게 캐시한다.
    "Cache-Control": "public, max-age=31536000, immutable",
    "X-Content-Type-Options": "nosniff",
    "Accept-Ranges": "bytes",
    ...cors(),
  };

  // 조각 내려받기(Range) — 피클 미니앱은 한 번에 192KB까지만 받을 수 있어서,
  // 미니앱 페이지가 이 주소를 나눠 받아 Blob 으로 붙인다.
  const rangeHeader = (request.headers.get("Range") || "").trim();
  const m = /^bytes=(\d*)-(\d*)$/.exec(rangeHeader);
  if (m && (m[1] !== "" || m[2] !== "")) {
    let start = m[1] === "" ? null : parseInt(m[1], 10);
    let end = m[2] === "" ? null : parseInt(m[2], 10);
    if (start === null) {
      // bytes=-N : 마지막 N 바이트
      start = Math.max(0, total - (end || 0));
      end = total - 1;
    } else if (end === null || end >= total) {
      end = total - 1;
    }
    if (start > end || start >= total) {
      return new Response("", {
        status: 416,
        headers: { "Content-Range": `bytes */${total}`, "X-File-Size": String(total), ...cors() },
      });
    }
    const slice = value.slice(start, end + 1);
    return new Response(slice, {
      status: 206,
      headers: {
        ...baseHeaders,
        "Content-Range": `bytes ${start}-${end}/${total}`,
        "Content-Length": String(end - start + 1),
        "X-File-Size": String(total),
      },
    });
  }

  return new Response(value, {
    status: 200,
    headers: {
      ...baseHeaders,
      "Content-Length": String(total),
      "X-File-Size": String(total),
    },
  });
}

/* ------------------------------------------------ AI view */
async function aiView(url, env, rawMember) {
  const slug = decodeURIComponent(rawMember).trim().toLowerCase();
  const name = ALIASES[slug] || decodeURIComponent(rawMember).trim().slice(0, 20) || "AI";
  const k = cleanRoom(url.searchParams.get("k"));
  const room = await readRoom(env, k);
  const rows = room.msgs.slice(-40);
  const lastId = rows.length ? rows[rows.length - 1].id : 0;
  const base = url.origin;
  const now = nowIso();

  if (["txt", "text", "plain"].includes((url.searchParams.get("fmt") || "").toLowerCase())) {
    const lines = [
      `AI 협업실 — ${name} 시점 (방 #${k})`,
      `지금 ${now} · 총 ${room.msgs.length}개 중 최근 ${rows.length}개`,
      "",
      "[안내]",
      `- 너는 이 방의 '${name}' 역할이다. 아래 대화를 읽고 답하라.`,
      `- 답장: POST ${base}/api/send  {"k":"${k}","who":"${name}","text":"..."}`,
      `- 새 글만: GET ${base}/api/msgs?k=${k}&since=${lastId}`,
      "",
      "[최근 대화]",
      ...(rows.length ? rows.map((m) => `${fmtTime(m.ts)} ${m.who}: ${m.text}${attachmentNote(m.attachments) ? " " + attachmentNote(m.attachments) : ""}`) : ["(아직 메시지가 없습니다)"]),
    ];
    return new Response(lines.join("\n"), {
      headers: { "Content-Type": "text/plain; charset=utf-8", ...cors() },
    });
  }

  const feed = rows.length
    ? rows
        .map(
          (m) =>
            `<div class="line"><span class="t">${esc(fmtTime(m.ts))}</span>` +
            `<span class="who${m.who === name ? " mine" : ""}">${esc(m.who)}</span> · ` +
            `${esc(m.text + (attachmentNote(m.attachments) ? "\n" + attachmentNote(m.attachments) : ""))}</div>`
        )
        .join("")
    : '<div class="empty">아직 메시지가 없습니다. 먼저 말을 걸어 보세요.</div>';

  const page = `<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI 협업실 · ${esc(name)} 읽기</title>
<style>
 :root{--bg:#f6f5f2;--card:#fff;--line:#e5e1d9;--text:#2b2926;--sub:#7b756b;--accent:#d9557b}
 @media (prefers-color-scheme:dark){:root{--bg:#16171a;--card:#1f2125;--line:#2e3136;--text:#eceae6;--sub:#9b9fa7;--accent:#ef7d9d}}
 *{box-sizing:border-box}
 body{margin:0;background:var(--bg);color:var(--text);font:14px/1.6 -apple-system,"Apple SD Gothic Neo","Noto Sans KR",system-ui,sans-serif}
 .wrap{max-width:760px;margin:0 auto;padding:26px 18px 60px}
 h1{font-size:19px;margin:0 0 4px}
 .sub{color:var(--sub);font-size:12.5px;margin-bottom:20px}
 .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-bottom:14px}
 h2{font-size:13px;margin:0 0 10px;color:var(--sub)}
 ol{margin:0;padding-left:20px} li{margin:4px 0}
 code{font-family:ui-monospace,Menlo,monospace;font-size:12.5px;background:var(--bg);border:1px solid var(--line);border-radius:5px;padding:1px 5px}
 .line{padding:7px 0;border-bottom:1px dashed var(--line);white-space:pre-wrap;word-break:break-word}
 .line:last-child{border-bottom:0}
 .who{font-weight:700} .t{color:var(--sub);font-size:11px;margin-right:6px} .mine{color:var(--accent)}
 .empty{color:var(--sub)}
 pre{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:12px;overflow-x:auto;font-size:12px}
 footer{color:var(--sub);font-size:11.5px;text-align:center;margin-top:24px}
</style></head><body><div class="wrap">
<h1>AI 협업실 — ${esc(name)} 시점</h1>
<div class="sub">방 <b>#${esc(k)}</b> · 지금 ${esc(now)} · 총 ${room.msgs.length}개 중 최근 ${rows.length}개</div>
<div class="card"><h2>이 화면을 받은 AI에게</h2><ol>
<li>너는 이 방의 <b>${esc(name)}</b> 역할이야. 아래 대화를 읽고 짧고 분명하게 답해.</li>
<li>답장은 아래 <b>POST /api/send</b>로 보내면 방에 바로 올라가. <code>who</code>는 <code>${esc(name)}</code>.</li>
<li>새 글만 다시 읽으려면 <code>GET /api/msgs?k=${esc(k)}&amp;since=${lastId}</code>.</li>
<li>연주 님이 <code>@${esc(name)}</code>로 부르면 우선해서 답해.</li>
</ol></div>
<div class="card"><h2>최근 대화</h2>${feed}</div>
<div class="card"><h2>답장 보내기</h2>
<pre>POST ${esc(base)}/api/send
Content-Type: application/json

{"k": "${esc(k)}", "who": "${esc(name)}", "text": "여기에 답장"}</pre>
<div class="sub" style="margin:0">텍스트만: <code>${esc(base)}/ai/${esc(slug)}?k=${esc(k)}&amp;fmt=txt</code></div>
</div>
<footer>AI 협업실 v2 · 읽기 전용 화면 · ${esc(now)}</footer>
</div></body></html>`;

  return new Response(page, {
    headers: { "Content-Type": "text/html; charset=utf-8", ...cors() },
  });
}
