/**
 * AI 협업실 v1 — Cloudflare Workers 백엔드
 *
 * KV 바인딩: ROOM_KV (wrangler.toml 에서 설정)
 * 정적 파일: ./public (Workers Assets)
 */

const BASE_MEMBERS = ["연주", "피클", "챗GPT", "클로드", "제미나이"];
const MAX_MSGS = 400;
const MAX_TEXT = 8000;

const ALIASES = {
  pickle: "피클", "피클": "피클",
  chatgpt: "챗GPT", gpt: "챗GPT",
  claude: "클로드", "클로드": "클로드",
  gemini: "제미나이", "제미나이": "제미나이",
  yeonju: "연주", "연주": "연주",
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors() });
    }

    try {
      if (path === "/api/msgs" && request.method === "GET") return await apiMsgs(url, env);
      if (path === "/api/send" && request.method === "POST") return await apiSend(request, env);
      if (path === "/health") return json({ ok: true, now: nowIso() });
      if (path.startsWith("/ai/") && request.method === "GET") return await aiView(url, env, path.slice(4));
    } catch (err) {
      return json({ ok: false, error: String(err && err.message ? err.message : err) }, 500);
    }

    // 정적 파일(public/index.html 등)은 Assets 바인딩이 처리
    return env.ASSETS.fetch(request);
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

/* ------------------------------------------------ API */
async function apiMsgs(url, env) {
  const k = cleanRoom(url.searchParams.get("k"));
  const since = Number(url.searchParams.get("since") || 0) || 0;

  const room = await readRoom(env, k);
  const msgs = room.msgs.filter((m) => m.id > since);
  const members = [...new Set([...BASE_MEMBERS, ...room.msgs.map((m) => m.who)])];

  return json({ ok: true, room: k, members, msgs, now: nowIso() });
}

async function apiSend(request, env) {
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
  const text = String(data.text || "").trim();

  if (!text) return json({ ok: false, error: "text is required" }, 400);

  const room = await readRoom(env, k);
  const msg = {
    id: (room.seq || 0) + 1,
    who,
    text: text.slice(0, MAX_TEXT),
    ts: nowIso(),
  };
  room.seq = msg.id;
  room.msgs.push(msg);
  if (room.msgs.length > MAX_MSGS) room.msgs = room.msgs.slice(-MAX_MSGS);
  await writeRoom(env, k, room);

  return json({ ok: true, msg });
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
      ...(rows.length ? rows.map((m) => `${fmtTime(m.ts)} ${m.who}: ${m.text}`) : ["(아직 메시지가 없습니다)"]),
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
            `${esc(m.text)}</div>`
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
<footer>AI 협업실 v1 · 읽기 전용 화면 · ${esc(now)}</footer>
</div></body></html>`;

  return new Response(page, {
    headers: { "Content-Type": "text/html; charset=utf-8", ...cors() },
  });
}
