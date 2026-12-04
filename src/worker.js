/**
 * AI 협업실 v2 — Cloudflare Workers 백엔드
 *
 * KV 바인딩: ROOM_KV (wrangler.toml 에서 설정)
 * 정적 파일: ./public (Workers Assets)
 *
 * 무료 AI 3종 @멘션 자동 응답 (시크릿으로 키를 넣으면 켜짐)
 *   wrangler secret put GEMINI_API_KEY        → @제미나이
 *   wrangler secret put GROQ_API_KEY          → @그록
 *   wrangler secret put GITHUB_MODELS_TOKEN   → @깃허브 (※ 아래 GitHub Models 종료 안내 참고)
 *   @다같이 / @all → 설정된 AI 전부
 *
 * ※ GitHub Models 서비스 종료: 2026-07-30 부로 GitHub Models(playground·모델 카탈로그·
 *   추론 API·BYOK)가 전 고객 대상 완전 종료됐다. 구 주소 models.inference.ai.azure.com 은
 *   DNS 가 사라졌고, models.github.ai/inference 도 추론 응답 대신 "OK"(text/plain)만 돌려준다.
 *   @깃허브를 되살리려면 다른 무료 제공자로 교체해야 한다(Cloudflare Workers AI, Groq 등).
 */

const BASE_MEMBERS = ["연주", "피클", "제미나이", "그록", "깃허브"];
const BOT_NAMES = new Set(["피클", "챗GPT", "클로드", "제미나이", "그록", "깃허브"]);
const MAX_MSGS = 400;
const MAX_TEXT = 8000;
const REPLY_MAX = 2000;
const CONTEXT_LIMIT = 15;

const ALIASES = {
  pickle: "피클", "피클": "피클",
  chatgpt: "챗GPT", gpt: "챗GPT",
  claude: "클로드", "클로드": "클로드",
  gemini: "제미나이", "제미나이": "제미나이",
  groq: "그록", grok: "그록", "그록": "그록",
  github: "깃허브", "깃허브": "깃허브",
  yeonju: "연주", "연주": "연주",
};

const PROVIDER_ORDER = ["제미나이", "그록", "깃허브"];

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
  "그록": {
    aliases: ["그록", "groq"],
    keyEnv: "GROQ_API_KEY",
    modelEnv: "GROQ_MODEL",
    defaultModel: "llama-3.3-70b-versatile",
    label: "Groq",
    where: "https://console.groq.com/keys",
  },
  "깃허브": {
    aliases: ["깃허브", "github"],
    keyEnv: "GITHUB_MODELS_TOKEN",
    modelEnv: "GITHUB_MODEL",
    defaultModel: "openai/gpt-4o-mini", // GitHub Models REST API 는 publisher/model 형식
    label: "GitHub Models",
    where: "https://github.com/settings/tokens",
  },
};

const SYSTEM_PROMPT =
  "너는 AI 협업실의 {name}이야. 최근 대화를 보고 핵심만 간결하게 답해 줘. 답은 한국어로, 6문장 이내로.";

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
      if (path === "/health") {
        return json({ ok: true, now: nowIso(), version: "2", configured_ais: configuredAis(env) });
      }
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
    room.seq = msg.id;
    room.msgs.push(msg);
    saved.push(msg);
  });
  if (room.msgs.length > MAX_MSGS) room.msgs = room.msgs.slice(-MAX_MSGS);
  await writeRoom(env, k, room);
  return saved;
}

/* ------------------------------------------------ 무료 AI 설정 */
function providerConfig(env, name) {
  const p = PROVIDERS[name];
  if (!p) return null;
  let key = String(env[p.keyEnv] || "").trim();
  if (!key && Array.isArray(p.altKeyEnvs)) {
    for (const alt of p.altKeyEnvs) {
      key = String(env[alt] || "").trim();
      if (key) break;
    }
  }
  if (!key) return null;
  const model = String(env[p.modelEnv] || "").trim() || p.defaultModel;
  return { name: name, key: key, model: model, label: p.label };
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
      env: p.keyEnv,
      model: cfg ? cfg.model : p.defaultModel,
      configured: !!cfg,
      where: p.where,
    };
  });
}

function escapeRegExp(s) {
  return String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** 본문에서 @멘션된 AI 목록. @다같이/@all 이면 세 AI 전부. */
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

/* ------------------------------------------------ AI 호출 */
function noteFor(name) {
  return `아직 ${PROVIDERS[name].keyEnv}가 설정되지 않아 답장할 수 없어요.`;
}

function buildPrompt(history, who, text, name) {
  const lines = history.map((m) => `${m.who}: ${m.text}`);
  const convo = lines.length ? lines.join("\n") : "(아직 대화가 없어요)";
  return `최근 대화:\n${convo}\n\n새 메시지 — ${who}: ${text}\n\n위 흐름을 이어서 ${name}로서 답해 줘.`;
}

function cleanReply(name, text) {
  let out = String(text || "").trim();
  const prefix = new RegExp("^\\s*\\**\\s*" + escapeRegExp(name) + "\\s*\\**\\s*[:：]\\s*");
  out = out.replace(prefix, "");
  if (out.length > REPLY_MAX) out = out.slice(0, REPLY_MAX).replace(/\s+$/, "") + " …";
  return out;
}

async function postJson(url, payload, headers) {
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(headers || {}) },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(25000),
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
    { "x-goog-api-key": cfg.key }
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

async function askOpenAICompatible(cfg, system, prompt, url) {
  const data = await postJson(
    url,
    {
      model: cfg.model,
      messages: [
        { role: "system", content: system },
        { role: "user", content: prompt },
      ],
      temperature: 0.7,
      max_tokens: 900,
    },
    { Authorization: `Bearer ${cfg.key}` }
  );
  const choices = data.choices || [];
  if (!choices.length) throw new Error("응답이 비어 있어요");
  const text = String((choices[0].message || {}).content || "").trim();
  if (!text) throw new Error("응답이 비어 있어요");
  return text;
}

function askProvider(env, name, history, who, text) {
  const cfg = providerConfig(env, name);
  if (!cfg) return Promise.resolve({ who: name, text: noteFor(name) });
  const system = SYSTEM_PROMPT.replace("{name}", name);
  const prompt = buildPrompt(history, who, text, name);

  let task;
  if (name === "제미나이") task = askGemini(cfg, system, prompt);
  else if (name === "그록")
    task = askOpenAICompatible(cfg, system, prompt, "https://api.groq.com/openai/v1/chat/completions");
  else
    task = askOpenAICompatible(
      cfg,
      system,
      prompt,
      // 2026-07-30 GitHub Models 종료 이후로는 이 주소도 추론을 제공하지 않는다("OK" 응답).
      "https://models.github.ai/inference/chat/completions"
    );

  return task
    .then((reply) => {
      const cleaned = cleanReply(name, reply);
      if (!cleaned) throw new Error("응답이 비어 있어요");
      return { who: name, text: cleaned };
    })
    .catch((err) => ({
      who: name,
      text: `${name} 응답을 가져오지 못했어요. (${err && err.message ? err.message : "오류"})`,
    }));
}

/** waitUntil 안에서 돌아가는 답장 생성 — 끝나면 한 번에 저장. */
async function generateReplies(env, k, who, text, names, history) {
  const results = await Promise.all(
    names.map((name) => askProvider(env, name, history, who, text))
  );
  try {
    await appendMessages(env, k, results);
  } catch (e) {
    /* KV 쓰기 실패는 조용히 무시 — 다음 폴링에 영향 없음 */
  }
}

/* ------------------------------------------------ API */
async function apiMsgs(url, env) {
  const k = cleanRoom(url.searchParams.get("k"));
  const since = Number(url.searchParams.get("since") || 0) || 0;

  const room = await readRoom(env, k);
  const msgs = room.msgs.filter((m) => m.id > since);
  const members = [...new Set([...BASE_MEMBERS, ...room.msgs.map((m) => m.who)])];

  return json({
    ok: true,
    room: k,
    members: members,
    msgs: msgs,
    configured_ais: configuredAis(env),
    now: nowIso(),
  });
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

  if (!text) return json({ ok: false, error: "text is required" }, 400);

  // 사람 메시지에만 반응하고, 맥락은 '이 메시지 직전'까지 쓴다.
  const names = BOT_NAMES.has(who) ? [] : mentionedAis(text);
  const room = await readRoom(env, k);
  const history = names.length ? room.msgs.slice(-CONTEXT_LIMIT).map((m) => ({ who: m.who, text: m.text })) : [];

  const pending = names.filter((n) => !!providerConfig(env, n));
  const notices = names.filter((n) => !providerConfig(env, n)).map((n) => ({ who: n, text: noteFor(n) }));

  const saved = await appendMessages(env, k, [{ who: who, text: text }].concat(notices));
  const userMsg = saved[0];
  const savedNotices = saved.slice(1);

  if (pending.length) {
    // 사용자의 전송은 즉시 끝내고, 답장은 화면의 3초 폴링이 가져간다.
    ctx.waitUntil(generateReplies(env, k, who, text, pending, history));
  }

  return json({
    ok: true,
    msg: userMsg,
    replies: savedNotices,
    pending: pending,
    mentioned: names,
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
<footer>AI 협업실 v2 · 읽기 전용 화면 · ${esc(now)}</footer>
</div></body></html>`;

  return new Response(page, {
    headers: { "Content-Type": "text/html; charset=utf-8", ...cors() },
  });
}
