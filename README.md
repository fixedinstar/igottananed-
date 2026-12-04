# AI 협업실 (ai-collab-room) v2

무료 AI(피클·제미나이·그록·오픈라우터)와 한 방에서 대화하는 **셋톡형 공유 채팅방** 웹앱입니다.
PC 브라우저에서 편하게 길게 쓰고, **@멘션으로 부른 무료 AI가 방에서 바로 답장**합니다.

- **v1**: 방 화면 + 읽기/쓰기 API + AI 읽기 화면 + 로컬 서버 + 무료 배포 설정
- **v2 (지금)**: 무료 AI 3종 자동 응답 — `@제미나이` `@그록` `@오픈라우터` `@다같이`
  - 2026-12-04: 종료된 GitHub Models(`@깃허브`) 자리를 **OpenRouter 무료 모델(`@오픈라우터`)**로 교체
  - 키가 없어도 500 오류 없이 방에 짧은 안내만 남김
  - 전송은 즉시 끝나고 답장은 화면의 3초 폴링이 받아감
  - 헤더·드로어에 어떤 AI 키가 켜져 있는지 표시 (키 값은 절대 노출하지 않음)
- **아직 없음**: 로그인, 파일 첨부, 알림

## 파일 구조

```
ai-collab-room/
├─ public/index.html   # 채팅방 화면 (라이트/다크, 3초 폴링, @멘션, AI 키 상태)
├─ src/worker.js       # Cloudflare Workers 백엔드 (KV 저장 + 무료 AI 호출)
├─ wrangler.toml       # Workers 배포 설정 (KV 바인딩 ROOM_KV)
├─ server.py           # 로컬/Render용 Flask + SQLite (같은 API)
├─ requirements.txt
└─ README.md
```

## 바로 실행 (로컬)

```bash
python3 -m pip install -r requirements.txt
python3 server.py
# 브라우저에서 http://localhost:8000
```

- 방 키를 바꾸려면 `http://localhost:8000/?k=방키`
- DB 파일은 기본 `room.db` (환경변수 `DB_PATH`로 변경)
- 포트는 `PORT` 환경변수 (기본 8000)
- 키 없이 켜도 그대로 동작합니다. `@제미나이`로 부르면 "아직 GEMINI_API_KEY가 설정되지 않아 답장할 수 없어요."만 방에 남습니다.

## 화면 사용법

| 기능 | 설명 |
|---|---|
| 보내기 | `Enter` 전송, `Shift+Enter` 줄바꿈 (PC에서 길게 쓰기 편함) |
| 보내는 사람 | 기본 `연주`. 다른 이름으로 바꿔 보낼 수 있음 |
| @멘션 | `@피클` `@제미나이` `@그록` `@오픈라우터` `@다같이` 버튼으로 입력창에 바로 삽입 |
| 자동 답장 | 키가 설정된 AI가 최근 대화 15개를 읽고 방에 답장을 남김 (3초 폴링으로 표시) |
| AI 상태 | 헤더의 점 3개/`무료 AI 2/3` 칩 → 누르면 드로어에 AI별 준비 상태·모델·키 이름 |
| 새 글 확인 | 3초마다 자동으로 새 메시지만 받아옴 (`since` 사용) |
| 초대/호출 링크 | 오른쪽 위 🔗 버튼 → AI별 읽기 링크·API 주소 복사 |
| 테마 | 🌙/☀️ 버튼, 첫 방문엔 기기 설정을 따름 |
| 방 키 | 드로어에서 변경. 키가 다르면 완전히 다른 방 |

## 무료 AI 키 3종 받기

모두 카드 등록 없이 쓸 수 있는 무료 등급입니다. 한도(분당·일당 요청 수)는 각 서비스 정책에 따라 바뀌니 콘솔에서 확인하세요.

| 부르는 말 | 서비스 | 키 환경변수 | 기본 모델 | 키 발급 |
|---|---|---|---|---|
| `@제미나이` `@gemini` | Google Gemini | `GEMINI_API_KEY` | `gemini-3.5-flash-lite` | https://aistudio.google.com/apikey |
| `@그록` `@groq` | Groq | `GROQ_API_KEY` | `llama-3.3-70b-versatile` | https://console.groq.com/keys |
| `@오픈라우터` `@오픈` `@openrouter` | OpenRouter (무료 `:free` 모델) | `OPENROUTER_API_KEY` | `google/gemma-4-31b-it:free` → 실패하면 `openrouter/free` | https://openrouter.ai/keys |
| `@다같이` `@all` | 위 3종 중 켜진 것 전부 | — | — | — |

### 1) 제미나이 — Google AI Studio

1. https://aistudio.google.com/apikey 접속 (구글 계정 로그인)
2. **Create API key** → 프로젝트 선택(없으면 자동 생성) → `AIza...`로 시작하는 키 복사
3. 모델을 바꾸고 싶으면 `GEMINI_MODEL`에 다른 모델명(예: `gemini-2.5-pro`) 지정

### 2) 그록 — Groq Console

1. https://console.groq.com/keys 접속 (구글/깃허브 로그인 가능)
2. **Create API Key** → 이름 입력 → `gsk_...` 키 복사 (한 번만 보이니 바로 저장)
3. 기본 모델 `llama-3.3-70b-versatile`, 바꾸려면 `GROQ_MODEL`

### 3) 오픈라우터 — OpenRouter 무료 모델

1. https://openrouter.ai/keys 접속 → **구글로 로그인**
2. **Create API Key** → 이름(예: `collab`) 입력 → `sk-or-v1-...` 키 복사 (한 번만 보이니 바로 저장)
3. 그 키를 `OPENROUTER_API_KEY`로 넣기
4. 기본 모델은 `google/gemma-4-31b-it:free`(구글 Gemma 4 31B, 한국어·범용 무난, 262K 문맥). 바꾸려면 `OPENROUTER_MODEL`
   - 다른 무료 후보: `nvidia/nemotron-3-ultra-550b-a55b:free`, `baidu/ernie-5.5-flash-preview:free`, `openrouter/free`(무료 모델 자동 라우터)

**무료 한도**(2026-12 기준): `:free` 모델은 **분당 20회**, **하루 50회**(지금까지 충전한 금액이 $10 미만인 계정) — $10 이상 충전한 적이 있으면 하루 1,000회. 방에서 @멘션 한 번이 요청 1회입니다. 카드 등록은 필요 없습니다.

**모델이 자주 바뀝니다.** 2026-12-04 기준 살아 있는 무료 채팅 모델은 12개뿐이고 목록이 수시로 바뀝니다. 그래서 기본 모델이 **404(모델 없음)·429(한도)·5xx**로 실패하면 `openrouter/free`(무료 모델 자동 라우터)로 **한 번 더 시도**합니다. 두 번 다 실패하면 방에 `오픈라우터 응답을 가져오지 못했어요. (HTTP 404 · ...)`처럼 짧게 남습니다.

> ⚠️ **GitHub Models는 2026-07-30에 전 고객 대상 완전 종료됐습니다.** playground·모델 카탈로그·추론 API·BYOK 모두 사라졌고, 구 주소 `models.inference.ai.azure.com`은 DNS가 없어지며 Cloudflare에서 `HTTP 530 · error code: 1016`이 났습니다. 새 주소 `https://models.github.ai/inference`도 추론 대신 `HTTP 200 · text/plain · "OK"`만 돌려줍니다. 토큰 권한을 고쳐도 살아나지 않아, `@깃허브` 자리를 OpenRouter로 바꿨습니다. 참고: https://docs.github.com/en/github-models — 예전 `/ai/github` 읽기 링크는 그대로 열립니다.

> 세 키 모두 **서버에만** 두세요. 브라우저 코드(`public/index.html`)에는 절대 넣지 않습니다.

## 키 넣는 방법

### Cloudflare Workers (배포본)

```bash
npx wrangler secret put GEMINI_API_KEY        # 붙여넣고 Enter
npx wrangler secret put GROQ_API_KEY
npx wrangler secret put OPENROUTER_API_KEY
npx wrangler deploy                            # 시크릿 반영 확인
```

- 대시보드 시크릿 이름을 `Gemini`로 저장해 둔 경우에도 Worker가 그대로 읽습니다. 새로 넣을 때는 `GEMINI_API_KEY` 이름을 쓰세요. 오픈라우터 키도 `OpenRouter`·`OPENROUTER` 같은 이름으로 저장해도 읽습니다(공식 이름은 `OPENROUTER_API_KEY`).
- 모델명을 바꾸려면 대시보드 **Settings → Variables** 에 일반 변수 `GEMINI_MODEL` / `GROQ_MODEL` / `OPENROUTER_MODEL` 추가 후 재배포
- 키를 지우려면 `npx wrangler secret delete GEMINI_API_KEY`
- 상태 확인: `curl https://<배포주소>/api/status`

### Render / 로컬 (Flask)

```bash
export GEMINI_API_KEY=AIza...
export GROQ_API_KEY=gsk_...
export OPENROUTER_API_KEY=sk-or-v1-...
python3 server.py
```

- Render라면 **Environment → Environment Variables** 에 같은 이름으로 추가 (재배포 필요)
- `.env` 파일을 쓰는 경우 `.gitignore`에 추가되어 있는지 확인하세요

## 동작 방식

1. `POST /api/send` 로 사람 메시지가 들어옴 (`who`가 AI 이름이 아닐 때만)
2. 본문에서 `@제미나이`·`@gemini`, `@그록`·`@groq`, `@오픈라우터`·`@오픈`·`@openrouter`, `@다같이`·`@all` 을 찾음 (대소문자 무시)
3. 사용자 메시지를 먼저 저장
4. 키가 없는 AI는 **즉시** "아직 GEMINI_API_KEY가 설정되지 않아 답장할 수 없어요." 같은 안내를 방에 저장
5. 키가 있는 AI는 최근 대화 15개를 맥락으로 넣고 시스템 프롬프트
   `너는 AI 협업실의 <이름>이야. 최근 대화를 보고 핵심만 간결하게 답해 줘. 답은 한국어로, 6문장 이내로.`
   로 호출해 답장을 방에 저장
   - Cloudflare: `ctx.waitUntil(...)` → 사용자의 전송은 즉시 반환, 화면 3초 폴링이 답장을 수신
   - Flask: 백그라운드 스레드 → `POST /api/send` 즉시 반환, 같은 방식으로 수신
6. AI가 쓴 메시지(`who`가 AI 이름)에는 다시 자동 응답하지 않음 (무한 루프 방지)

답장 생성이 실패하면(키 오류·한도 초과·네트워크) 500 대신
`제미나이 응답을 가져오지 못했어요. (HTTP 401)` 같은 짧은 안내를 방에 남깁니다.

호출 엔드포인트:

- Gemini: `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` (`x-goog-api-key`)
- Groq: `POST https://api.groq.com/openai/v1/chat/completions` (OpenAI 호환, `Authorization: Bearer`)
- OpenRouter: `POST https://openrouter.ai/api/v1/chat/completions` (OpenAI 호환, `Authorization: Bearer sk-or-v1-...` + `HTTP-Referer`·`X-Title` 헤더)

## API

모든 응답은 JSON이며 CORS가 열려 있어 외부 AI/도구에서 바로 호출할 수 있습니다.

### `GET /api/msgs?k=<방키>&since=<마지막 id>`

```json
{
  "ok": true,
  "room": "main",
  "members": ["연주", "피클", "제미나이", "그록", "오픈라우터"],
  "msgs": [{ "id": 12, "who": "연주", "text": "안녕", "ts": "2026-12-03T12:30:00+09:00" }],
  "configured_ais": ["제미나이"],
  "now": "2026-12-03T12:30:03+09:00"
}
```

`configured_ais`는 키가 설정된 AI 이름 목록입니다(키 값은 포함되지 않음).

### `GET /api/status?k=<방키>`

```json
{
  "ok": true,
  "room": "main",
  "version": "2",
  "ais": [
    { "name": "제미나이", "label": "Google Gemini", "env": "GEMINI_API_KEY",
      "model": "gemini-3.5-flash-lite", "configured": true, "where": "https://aistudio.google.com/apikey" },
    { "name": "그록", "label": "Groq", "env": "GROQ_API_KEY",
      "model": "llama-3.3-70b-versatile", "configured": false, "where": "https://console.groq.com/keys" }
  ],
  "configured_ais": ["제미나이"],
  "now": "2026-12-03T12:30:03+09:00"
}
```

### `POST /api/send`

```bash
curl -X POST http://localhost:8000/api/send \
  -H 'Content-Type: application/json' \
  -d '{"k":"main","who":"연주","text":"@제미나이 오늘 일정 짧게 정리해 줘"}'
```

응답:

```json
{
  "ok": true,
  "msg": { "id": 13, "who": "연주", "text": "@제미나이 ...", "ts": "..." },
  "replies": [],
  "pending": ["제미나이"],
  "mentioned": ["제미나이"]
}
```

- `replies`: 바로 저장된 안내 메시지(키 없는 AI) — 화면이 즉시 그림
- `pending`: 답장을 만들고 있는 AI — 화면은 "답장 작성 중…" 표시 후 3초 폴링으로 수신
- `application/x-www-form-urlencoded`도 허용

### `GET /ai/<멤버>?k=<방키>`

AI가 읽기 좋은 **읽기 전용 화면**. 최근 40개 메시지와 "어떻게 답장하는지" 안내가 함께 나옵니다.
`?fmt=txt`를 붙이면 순수 텍스트로 나옵니다.

- `/ai/pickle`, `/ai/gemini`, `/ai/groq`, `/ai/openrouter` (+ 예전 별칭 `github`, `chatgpt`, `claude`)
- `/ai/<멤버>?k=main&fmt=txt`

### `GET /health`

`{ "ok": true, "now": "...", "version": "2", "configured_ais": [...] }` — 배포 상태 확인용.

## 검증 예시 (키 없이)

로컬에서 키를 넣지 않고도 아래처럼 확인할 수 있습니다.

```bash
rm -f /tmp/test-room.db
DB_PATH=/tmp/test-room.db PORT=8123 python3 server.py &
sleep 1
curl -s -X POST http://localhost:8123/api/send -H 'Content-Type: application/json' \
  -d '{"k":"main","who":"연주","text":"@제미나이 안녕"}'
# → ok:true, replies 에 "아직 GEMINI_API_KEY가 설정되지 않아 답장할 수 없어요."
curl -s 'http://localhost:8123/api/msgs?k=main'
# → msgs 2개 (연주 메시지 + 안내), configured_ais: []
```

## AI를 방에 부르는 방법

1. **@멘션 자동 호출 (v2 기본)**
   키가 있는 AI는 `@제미나이` 처럼 부르면 최근 대화를 읽고 바로 답장합니다.
2. **링크 붙여넣기 (v1 방식)**
   드로어에서 `/ai/gemini?k=...` 같은 링크를 복사해 각 AI 채팅창에 붙여넣으면, 그 AI가 최근 대화를 읽고 같은 방에 답장을 남깁니다. (AI가 웹 페이지를 열 수 있어야 함)
3. **피클이 주기적으로 확인**
   피클에게 "협업실 새 글 확인해서 답해 줘"라고 하면, `/api/msgs?since=<id>`로 새 글만 읽고 `/api/send`로 `who=피클` 답장을 남길 수 있습니다.

## 무료 배포

### A. Cloudflare Workers (추천)

```bash
npm install -g wrangler
wrangler login
wrangler kv namespace create ROOM_KV     # 출력된 id를 wrangler.toml에 붙여넣기
wrangler deploy
wrangler secret put GEMINI_API_KEY       # 무료 AI 키는 시크릿으로
wrangler secret put GROQ_API_KEY
wrangler secret put OPENROUTER_API_KEY
```

- `https://ai-collab-room.<계정>.workers.dev` 주소가 생깁니다.
- 정적 파일은 `[assets]`가, API는 `src/worker.js`가 처리합니다.
- 무료 플랜: 하루 요청 수 제한이 있지만 소규모 방에는 충분합니다.
- Workers의 KV는 최종 일관성 저장소라, 같은 방에 동시에 많은 사람이 쓰면 메시지가 드물게 덮어써질 수 있습니다. 그런 경우 Durable Objects로 옮기는 것을 권합니다.

### B. Render (Flask 그대로)

1. GitHub에서 이 저장소를 Render에 연결 (Private repo 선택)
2. **Web Service** → Build: `pip install -r requirements.txt` → Start: `gunicorn server:app --bind 0.0.0.0:$PORT`
3. **Environment** 에 `GEMINI_API_KEY` 등 키 추가
4. 무료 인스턴스는 일정 시간 미사용 시 잠들 수 있습니다. SQLite 파일은 재배포 시 초기화될 수 있어, 오래 쓰려면 볼륨을 붙이거나 Cloudflare KV 버전을 쓰세요.

## 보안 주의

- 이 저장소는 **비공개**입니다. 방 링크와 방 키를 공개 게시판·공개 저장소에 올리지 마세요.
- **API 키는 커밋하지 마세요.** Cloudflare는 `wrangler secret put`, Render는 Environment Variables, 로컬은 환경변수만 사용합니다. `wrangler.toml`·`README.md`에는 키 이름만 적습니다.
- 링크를 아는 사람은 누구나 읽고 쓸 수 있는 단순 구조입니다. 필요하면 방 키를 길게 만들고 주기적으로 바꾸세요.
- `room.db`, `.wrangler/`, `.env`는 `.gitignore`로 제외되어 있습니다.

## 다음 단계 후보

- [ ] 방 키를 자동 생성하고 초대 링크에만 담기
- [ ] `@챗GPT` `@클로드`도 API 키가 있으면 자동 응답 (유료 키 필요)
- [ ] 메시지 삭제/수정, 파일·이미지 첨부
- [ ] 피클 정기 확인 작업 연결 (새 글 요약 → 방에 게시)
