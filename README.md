# AI 협업실 (ai-collab-room) v2

무료 AI(피클·제미나이·오픈라우터·코히어·클라우드플레어)와 한 방에서 대화하는 **셋톡형 공유 채팅방** 웹앱입니다.
PC 브라우저에서 편하게 길게 쓰고, **부른 무료 AI가 방에서 바로 답장**합니다.
`@`태그 없이 그냥 말해도 **켜진 무료 AI가 함께 답하고**, `@제미나이`처럼 한 명만 지목할 수도 있습니다.

- **v1**: 방 화면 + 읽기/쓰기 API + AI 읽기 화면 + 로컬 서버 + 무료 배포 설정
- **v2 (지금)**: 무료 AI 4종 자동 응답 — 태그 없이 말하면 켜진 것 모두, `@제미나이` `@오픈라우터` `@코히어` `@클라우드플레어` `@다같이`
  - 2026-12-04: `@태그` 없이 말해도 켜진 무료 AI가 함께 답하도록 변경(태그를 풀어 달라는 요청). `@`멘션이 하나라도 있으면 지목된 AI만 답함
  - 2026-12-04: `@코히어`(Cohere Command A, Trial 키)와 `@클라우드플레어`(Cloudflare Workers AI, 바인딩) 추가
  - 2026-12-04: `@클플`을 `@클라우드플레어`로 이름 변경(연주 님 요청). 예전 `@클플`·`@클웨`·`@클페`·`@workersai`도 그대로 인식되고, 예전 이름으로 남은 대화는 참여자 목록에 중복으로 뜨지 않습니다
  - 2026-12-06: **사진·파일 첨부** — 입력창 옆 📎 로 사진/파일을 붙이고(말 없이 첨부만도 가능), 이미지는 방에 바로 보이고 눌러서 크게 봄. 파일 하나 5MB까지, 90일 보관
  - 2026-12-12: **답변 문단·줄바꿈** — AI가 문장을 한 덩어리로 붙여 답해 읽기 불편하다는 요청으로, `SYSTEM_PROMPT`(Workers 판·Flask 판)가 내용·주제에 맞게 문단을 나누고 문단 사이에 빈 줄(엔터 두 번)을 넣어 답하도록 지시한다. 나열은 `• ` 항목 줄, 마크다운 기호(`**`, `#`)는 쓰지 않는다. 한국어·6문장 이내 기조는 그대로이고, 말풍선 CSS는 원래부터 `white-space:pre-wrap` 이라 줄바꿈이 화면에 그대로 보인다(연주 님 요청 "협업실 대답할 때 문장을 붙여서 대답하니 읽기 불편해. 내용에 맞게 문단을 나누거나 줄바꿈 및 엔터가 필요해.")
  - 2026-12-12: **아침 인사 규칙 제거** — 2026-12-07 에 넣었던 인사 지시(한국 시간 오전 8시 이후 그 AI의 첫 답에 `안녕하세요, 대표님. 좋은 아침입니다.` 붙이기)와 그 판단에 쓰던 세팅(시각·오늘 말했는지 추적, `/health` 의 `greeting` 표시)을 Workers 판·Flask 판 모두에서 걷어냈다. 이제 답은 `SYSTEM_PROMPT` 만으로 만들고, AI가 필요하면 스스로 인사한다(연주 님 요청 "협업실 애들 인사문구 없애줘. 세팅값 없게 해.")
  - 2026-12-07: **메시지 삭제** — 내 글에 `삭제` 버튼이 늘 보이고(마우스를 올리지 않아도), 방 주인 `연주`는 남의 글도 지울 수 있다. 누르면 말풍선 아래에 `이 메시지를 지울까요? 취소·삭제` 한 줄이 떠 한 번 더 확인하고, `POST /api/delete` 로 지운다. 다른 화면·새로고침에서도 3초 폴링이 `dsince`(삭제 번호) 이후 지워진 글만 받아 새로고침 없이 사라진다. 지운 글의 첨부 파일도 함께 정리
  - 2026-12-07: **메시지 수정** — 내가 보낸 글에 `수정` 버튼이 늘 보이고(마우스를 올리지 않아도), 말풍선이 입력칸으로 바뀌어 글자를 고친다. 저장하면 `POST /api/edit` 로 글자만 바뀌고 `(수정됨)` 이 붙으며, AI는 다시 부르지 않는다. 다른 화면·새로고침에서도 3초 폴링이 `esince`(수정 번호) 이후 고쳐진 글만 받아 말풍선 글자만 갈아 끼운다
  - 2026-12-06: **첨부 내려받기 수정** — 파일 칩을 눌렀을 때 `target=_blank`(새 탭)로 열던 것을 Blob 저장(`fetch` → `<a download>`)으로 바꿔, 아이폰 홈 화면 앱·웹뷰에서도 빈 탭 없이 실제로 내려받힘. `/api/file` 에 Range(조각 내려받기) 지원 — 피클 미니앱은 128KB씩 나눠 받아 붙임
  - 키가 없어도 500 오류 없이 방에 짧은 안내만 남김
  - 전송은 즉시 끝나고 답장은 화면의 3초 폴링이 받아감
  - 헤더·드로어에 어떤 AI 키가 켜져 있는지 표시 (키 값은 절대 노출하지 않음)
- **아직 없음**: 로그인, 푸시 알림(앱을 완전히 닫아 둔 상태의 실시간 알림)

## 파일 구조

```
ai-collab-room/
├─ public/index.html   # 채팅방 화면 (라이트/다크, 3초 폴링, @멘션, AI 키 상태)
├─ public/manifest.webmanifest  # 홈 화면 웹앱 설정(이름·standalone·아이콘)
├─ src/worker.js       # Cloudflare Workers 백엔드 (KV 저장 + 무료 AI 호출)
├─ wrangler.toml       # Workers 배포 설정 (KV 바인딩 ROOM_KV)
├─ server.py           # 로컬/Render용 Flask + SQLite (같은 API)
├─ requirements.txt
└─ README.md
```

## 테스트 (붙여넣기 첨부)

```bash
python3 -m pip install flask playwright
python3 -m playwright install chromium
python3 tests/test_paste.py
```

임시 DB·업로드 폴더와 방(`test-attach-1206`)을 따로 써서 `main` 방은 건드리지 않습니다.
붙여넣기 → 대기 칩(이름 `screenshot-…`) → `/api/upload` → 방에 사진까지 확인합니다.

## 테스트 (메시지 수정·삭제)

```bash
python3 tests/test_edit.py                      # 수정 규칙·폴링(esince)·배선 검사
python3 tests/test_delete.py                    # 삭제 규칙(drev·deleted)·배선 검사
python3 tests/test_greeting.py                  # 인사 규칙·세팅이 남아 있지 않은지 검사
python3 tests/mock_room.py 8097 &               # 규칙을 흉내 내는 검사용 서버
python3 tests/test_edit_ui.py "http://127.0.0.1:8097/?k=test-edit-1207"
python3 tests/test_delete_ui.py "http://127.0.0.1:8097/?k=test-del-1207"

# 배포본 (전용 방만 씀 — main 은 건드리지 않음)
python3 tests/test_edit_ui.py "https://igottanamed.fixedinstar.workers.dev/?k=test-edit-1207"
python3 tests/test_delete_ui.py "https://igottanamed.fixedinstar.workers.dev/?k=test-del-1207"
```

## 테스트 (답변 문단·줄바꿈)

```bash
python3 tests/test_format_prompt.py    # 두 판 SYSTEM_PROMPT·cleanReply·말풍선 pre-wrap 검사
python3 tests/test_worker_parse.py     # worker.js 전체 quickjs 파싱·fetch 핸들러 확인
```

## 테스트 (파일 내려받기)

```bash
# 배포본 그대로: 파일 칩 클릭 → download 이벤트·파일 이름·바이트, 새 탭이 열리지 않는지
python3 tests/test_file_download.py "https://igottanamed.fixedinstar.workers.dev/?k=main"

# 고친 코드를 로컬에서 보고 싶을 때(페이지는 로컬, /api 는 실제 워커)
python3 tests/page_harness.py 8098 &
python3 tests/test_file_download.py "http://127.0.0.1:8098/?k=main"
```

`tests/page_harness.py` 는 `public/` 을 그대로 내주고 `/api/...` 만 워커로 넘깁니다.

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
| @멘션 | `@피클` `@제미나이` `@오픈라우터` `@코히어` `@클라우드플레어` `@다같이` 버튼으로 입력창에 바로 삽입 |
| 태그 없이 말하기 | `@` 없이 그냥 보내면 켜진 무료 AI가 함께 답함(키·바인딩이 있는 AI만). 한 명만 부르려면 `@코히어`처럼 지목 |
| 자동 답장 | 키가 설정된 AI가 자기 마지막 발언 이후 대화를 읽고(최소 15개·최대 100개) 방에 답장을 남김 (3초 폴링으로 표시). 시간대에 따른 인사 지시는 없다(2026-12-12 제거) |
| AI 상태 | 헤더의 점 4개/`무료 AI 4/4` 칩 → 누르면 드로어에 AI별 준비 상태·모델·키 이름 |
| 새 글 확인 | 3초마다 자동으로 새 메시지만 받아옴 (`since` 사용). 화면이 가려져 있으면 12초마다 |
| 안 읽은 메시지 | 보고 있지 않거나 위로 올려 둔 사이 온 새 글이 있으면 탭 제목 `(3) AI 협업실`, 입력창 위 `↓ 새 메시지 3개` 배지, 홈 화면 아이콘 숫자 배지(iOS 16.4+ 홈 화면 웹앱·안드로이드 크롬)에 함께 표시. 배지를 누르거나 맨 아래로 내리면 0으로 초기화 |
| 초대/호출 링크 | 오른쪽 위 🔗 버튼 → AI별 읽기 링크·API 주소 복사 |
| 테마 | 🌙/☀️ 버튼, 첫 방문엔 기기 설정을 따름 |
| 붙여넣기(Ctrl+V) | PC에서 `Win+Shift+S`·`PrtSc`·`Cmd+Ctrl+Shift+4`로 찍은 화면이나 복사한 사진을 입력창에서 `Ctrl+V`(`Cmd+V`)로 붙여넣으면 📎와 같은 대기 칩으로 들어감. 이름 없는 캡처는 `screenshot-YYYYMMDD-HHMMSS.png`로 저장되고, 글만 붙여넣으면 브라우저 기본 붙여넣기 그대로. 엑셀·한글처럼 글+그림이 함께 오면 그림은 첨부로, 글은 입력창에 남음 |
| 사진·파일 첨부 | 입력창 옆 📎 — 사진 보관함/카메라/파일에서 고름(한 번에 6개, 파일 하나 5MB까지). 1.5MB 넘는 사진은 올리기 전에 긴 변 1600px JPEG로 줄여 폰에서 빠르게 올라감. 붙인 것은 입력창 위 미리보기 칩의 ✕ 로 빼고, 글 없이 첨부만 보내도 됨. 이미지는 방에 바로 보이고 누르면 크게 열림, 그 밖의 파일은 이름·크기가 붙은 내려받기 칩 |
| 메시지 수정 | 내가 보낸 글에 `수정` 버튼(늘 보임) → 말풍선이 입력칸으로 바뀜 → `저장`(PC는 Ctrl/⌘+Enter)·`취소`(Esc). 고친 글에는 `(수정됨)`. 남의 글은 고칠 수 없고(서버가 403), 수정은 AI를 다시 부르지 않음 |
| 메시지 삭제 | 내 글에 `삭제` 버튼(늘 보임). 방 주인 `연주`는 남의 글도 지울 수 있음. 누르면 `이 메시지를 지울까요?` 한 줄에서 `삭제`/`취소`를 한 번 더 고름 — 다른 탭·폰에서도 3초 폴링으로 사라짐 |
| 방 키 | 드로어에서 변경. 키가 다르면 완전히 다른 방 |

## 무료 AI 4종 켜기

네 곳 모두 별도 결제 없이 쓸 수 있는 무료 등급입니다. 한도(분당·일당 요청 수)는 각 서비스 정책에 따라 바뀌니 콘솔에서 확인하세요.

| 부르는 말 | 서비스 | 켜는 법 | 기본 모델 | 키 발급 |
|---|---|---|---|---|
| `@제미나이` `@gemini` | Google Gemini | `GEMINI_API_KEY` 시크릿 | `gemini-3.5-flash-lite` | https://aistudio.google.com/apikey |
| `@오픈라우터` `@오픈` `@openrouter` | OpenRouter (무료 `:free` 모델) | `OPENROUTER_API_KEY` 시크릿 | `google/gemma-4-26b-a4b-it:free` → 14초 타임아웃·오류면 `openrouter/free` | https://openrouter.ai/keys |
| `@코히어` `@cohere` | Cohere (Trial 키) | `COHERE_API_KEY` 시크릿 | `command-a-03-2025` → 404·429·5xx·타임아웃이면 `command-r7b-12-2024` | https://dashboard.cohere.com/api-keys |
| `@클라우드플레어` `@클플` `@클웨` `@클페` `@workersai` | Cloudflare Workers AI | `wrangler.toml`의 `[ai]` 바인딩(시크릿 불필요) | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` | 없음 (바인딩만 있으면 됨) |
| `@다같이` `@all` | 위 4종 중 켜진 것 전부 | — | — | — |
| (태그 없음) | 사람이 `@` 없이 보낸 말 → 위 4종 중 켜진 것 전부 | — | — | — |

### 1) 제미나이 — Google AI Studio

1. https://aistudio.google.com/apikey 접속 (구글 계정 로그인)
2. **Create API key** → 프로젝트 선택(없으면 자동 생성) → `AIza...`로 시작하는 키 복사
3. 모델을 바꾸고 싶으면 `GEMINI_MODEL`에 다른 모델명(예: `gemini-2.5-pro`) 지정

### 2) 오픈라우터 — OpenRouter 무료 모델

1. https://openrouter.ai/keys 접속 → **구글로 로그인**
2. **Create API Key** → 이름(예: `collab`) 입력 → `sk-or-v1-...` 키 복사 (한 번만 보이니 바로 저장)
3. 그 키를 `OPENROUTER_API_KEY`로 넣기
4. 기본 모델은 `google/gemma-4-26b-a4b-it:free`(구글 Gemma 4 26B A4B — MoE라 토큰당 3.8B만 활성, 31B보다 훨씬 빠르고 한국어는 거의 같은 품질, 262K 문맥). 바꾸려면 `OPENROUTER_MODEL`
   - 다른 무료 후보: `nvidia/nemotron-3.5-lightning:free`(3B 활성·고속), `baidu/ernie-5.5-flash-preview:free`, `openrouter/free`(무료 모델 자동 라우터)

**무료 한도**(2026-12 기준): `:free` 모델은 **분당 20회**, **하루 50회**(지금까지 충전한 금액이 $10 미만인 계정) — $10 이상 충전한 적이 있으면 하루 1,000회. 방에서 @멘션 한 번이 요청 1회입니다. 카드 등록은 필요 없습니다.

**모델이 자주 바뀝니다.** 2026-12-04 기준 살아 있는 무료 채팅 모델은 12개뿐이고 목록이 수시로 바뀝니다. 그래서 기본 모델이 **14초 안에 답하지 않거나(타임아웃), 404(모델 없음)·429(한도)·5xx**로 실패하면 `openrouter/free`(무료 모델 자동 라우터)로 **한 번 더 14초** 시도합니다(합계 최대 28초). 키 오류(401/403)는 같은 키라 폴백하지 않습니다. 두 번 다 실패하면 방에 `오픈라우터 응답을 가져오지 못했어요. (HTTP 404 · ...)`처럼 짧게 남습니다.

> 키는 모두 **서버에만** 두세요. 브라우저 코드(`public/index.html`)에는 절대 넣지 않습니다. `@클라우드플레어`는 키 없이 `[ai]` 바인딩으로만 켜집니다.

### 3) 코히어 — Cohere Trial 키

1. https://dashboard.cohere.com/api-keys 접속 (구글·이메일로 가입/로그인)
2. **Trial key** 를 만들고 복사 (월 1,000회까지 무료, 분당 20회)
3. 그 키를 `COHERE_API_KEY` 로 넣기
   - Cloudflare: `npx wrangler secret put COHERE_API_KEY`
   - 로컬: `export COHERE_API_KEY=...`
4. 기본 모델은 `command-a-03-2025`(Command A — 256K 문맥, 한국어 포함 다국어, Trial 20회/분). 더 새 모델을 쓰려면 `COHERE_MODEL` 에 `command-a-plus-05-2026` 처럼 지정
   - `command-a-03-2025` 가 404·429·5xx·타임아웃으로 실패하면 `command-r7b-12-2024`(가볍고 빠름)로 **한 번 더** 시도합니다
5. 호출: `POST https://api.cohere.com/v2/chat` · 헤더 `Authorization: Bearer <key>` · 본문 `{model, messages:[{role:"system"|"user",content}]}` · 응답 `message.content[{type:"text",text}]`

### 4) 클라우드플레어 — Cloudflare Workers AI

키를 받을 필요가 없습니다. `wrangler.toml` 에 아래가 들어 있으면 배포할 때 바인딩이 생기고 `@클라우드플레어`가 켜집니다.

```toml
[ai]
binding = "AI"
```

- 무료 플랜에 **하루 10,000 뉴런** 이 포함돼 있습니다(짧은 채팅 답장 기준이면 하루 수백 번 수준).
- 기본 모델 `@cf/meta/llama-3.3-70b-instruct-fp8-fast`(24K 문맥). 바꾸려면 대시보드 **Settings → Variables** 에 `WORKERS_AI_MODEL` 추가 후 재배포
- Workers AI 는 `env.AI.run(model, {messages})` 로 부르고 답은 `{response:"..."}`(또는 OpenAI 호환 `choices[0].message.content`)로 옵니다.
- `server.py`(로컬 Flask)에는 `env.AI` 바인딩이 없어 `@클라우드플레어`는 항상 "아직 Cloudflare Workers AI 바인딩(AI)이 없어 답장할 수 없어요." 안내를 남깁니다.

## 키 넣는 방법

### Cloudflare Workers (배포본)

```bash
npx wrangler secret put GEMINI_API_KEY        # 붙여넣고 Enter
npx wrangler secret put OPENROUTER_API_KEY
npx wrangler secret put COHERE_API_KEY
npx wrangler deploy                            # 시크릿·[ai] 바인딩 반영 확인
```

- 대시보드 시크릿 이름을 `Gemini`로 저장해 둔 경우에도 Worker가 그대로 읽습니다. 새로 넣을 때는 `GEMINI_API_KEY` 이름을 쓰세요. 오픈라우터 키도 `OpenRouter`·`OPENROUTER`, 코히어 키도 `Cohere`·`COHERE` 같은 이름으로 저장해도 읽습니다(공식 이름은 `OPENROUTER_API_KEY`·`COHERE_API_KEY`).
- 모델명을 바꾸려면 대시보드 **Settings → Variables** 에 일반 변수 `GEMINI_MODEL` / `OPENROUTER_MODEL` / `COHERE_MODEL` / `WORKERS_AI_MODEL` 추가 후 재배포
- 키를 지우려면 `npx wrangler secret delete GEMINI_API_KEY`
- 상태 확인: `curl https://<배포주소>/api/status`

### Render / 로컬 (Flask)

```bash
export GEMINI_API_KEY=AIza...
export OPENROUTER_API_KEY=sk-or-v1-...
python3 server.py
```

- Render라면 **Environment → Environment Variables** 에 같은 이름으로 추가 (재배포 필요)
- `.env` 파일을 쓰는 경우 `.gitignore`에 추가되어 있는지 확인하세요

## 동작 방식

1. `POST /api/send` 로 사람 메시지가 들어옴 (`who`가 AI 이름이 아닐 때만)
2. 본문에 `@`멘션이 하나도 없으면 **켜진 무료 AI 전부**(키·바인딩이 있는 것)가 응답 대상이 됨. `@`멘션이 있으면 지목된 AI만 고름 (대소문자 무시)
   - `@제미나이`·`@gemini` → 제미나이만, `@오픈라우터`·`@오픈`·`@openrouter` → 오픈라우터만
   - `@코히어`·`@cohere` → 코히어만, `@클라우드플레어`·`@클플`·`@클웨`·`@클페`·`@workersai` → 클라우드플레어만
   - `@다같이`·`@all` → 4종 전부(그 중 켜진 것)
   - `@피클`처럼 자동 호출 AI가 아닌 이름을 부르면 즉시 답하는 AI는 없음(피클은 자기 주기 확인으로 답함)
   - 태그 없이 자동으로 부른 경우에는 키가 없는 AI의 안내를 방에 남기지 않음
3. 사용자 메시지를 먼저 저장
4. 키(바인딩)가 없는 AI는 **즉시** "아직 GEMINI_API_KEY가 설정되지 않아 답장할 수 없어요." / "아직 Cloudflare Workers AI 바인딩(AI)이 없어 답장할 수 없어요." 같은 안내를 방에 저장
5. 키가 있는 AI는 `historyFor`로 고른 자기 구간(마지막 발언 이후 전부, 최소 최근 15개, 최대 100개·20,000자)을 맥락으로 넣고 시스템 프롬프트
   `너는 AI 협업실의 <이름>이야. 최근 대화를 보고 핵심만 간결하게, 한국어로 6문장 이내로 답해. 문장을 한 덩어리로 이어 붙이지 말고, 내용과 주제가 바뀌는 곳에서 문단을 나눠 써. 문단 사이에는 빈 줄(엔터 두 번)을 넣고 …`
   로 호출해 답장을 방에 저장
   - Cloudflare: `ctx.waitUntil(...)` → 사용자의 전송은 즉시 반환, 화면 3초 폴링이 답장을 수신
   - Flask: 백그라운드 스레드 → `POST /api/send` 즉시 반환, 같은 방식으로 수신
6. AI가 쓴 메시지(`who`가 AI 이름)에는 다시 자동 응답하지 않음 (무한 루프 방지)

답장 생성이 실패하면(키 오류·네트워크·타임아웃) 500 대신
`제미나이 응답을 가져오지 못했어요. (HTTP 401)` 같은 짧은 안내를 방에 남깁니다.

**한도 초과(2026-12-07)** 는 다르게 남깁니다. 우리 서버에는 호출 제한을 두지 않고(대화량이 많지 않음),
각 공급사 무료 한도(`HTTP 429`·`RESOURCE_EXHAUSTED`·`neurons` 소진 등)에 걸려 답하지 못했을 때는
그 AI가 마지막으로 인사를 남깁니다 — 언제 풀리는지와 함께, `~에 풀릴 예정이니 그때 다시 뵙겠습니다!` 톤으로.

| AI | 분당 한도 | 기간 한도(리셋 기준) |
|---|---|---|
| `@제미나이` | 약 1분 뒤 | 오늘 무료 한도 소진 → **한국 오후 5시쯤**(미국 자정 기준) |
| `@오픈라우터` | 약 1분 뒤 | `:free` 일일 할당 소진 → **내일 오전 9시**(UTC 자정) |
| `@코히어` | 약 1분 뒤 | Trial 월 1,000회 소진 → **다음 달 1일** (429 안내문에 분당·월 한도가 함께 와서 두 시점을 같이 적음) |
| `@클라우드플레어` | 약 1분 뒤 | 오늘 무료 뉴런 소진 → **내일 오전 9시**(UTC 자정) |

원문 오류에서 분당(`per minute`·`RPM`·`rate limit`)인지 일일·월간(`per day`·`daily`·`per month`·`neurons`·`credits`)인지
읽히면 그에 맞는 문구를 고르고, 알 수 없으면 자연스러운 기본 문구를 씁니다.
검사: `python3 tests/test_quota_notice.py` (worker.js 의 해당 구역을 quickjs 로 실행).

**한도로 빠졌다 돌아온 AI는 밀린 대화를 다 읽습니다(2026-12-07).**
예전에는 모든 AI에 '최근 15개'만 줬는데, 지금은 `historyFor(name, 방 전체)` 가 AI 마다 읽을 구간을 고릅니다.

- 자기 마지막 발언이 있으면 → **그 발언부터 지금까지 전부** (최소 최근 15개는 보장)
- 한 번도 발언한 적 없으면 → 방 처음부터
- 안전 상한: **최대 100개 · 20,000자**. 넘으면 오래된 것부터 빠지고, 앞에 `(안내): 대화가 길어 앞의 N개는 생략했어요.` 한 줄이 붙습니다

검사: `python3 tests/test_history_window.py`.

호출 엔드포인트:

- Gemini: `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` (`x-goog-api-key`)
- OpenRouter: `POST https://openrouter.ai/api/v1/chat/completions` (OpenAI 호환, `Authorization: Bearer sk-or-v1-...` + `HTTP-Referer`·`X-Title` 헤더)
- Cohere: `POST https://api.cohere.com/v2/chat` (`Authorization: Bearer <trial key>`, `X-Client-Name`) — 요청 `{model, messages, temperature, max_tokens}`, 응답 `message.content[{type:"text",text}]`
- Workers AI: 바인딩 `env.AI.run("@cf/meta/llama-3.3-70b-instruct-fp8-fast", {messages, max_tokens, temperature})` — 응답 `{response}` 또는 `choices[0].message.content`

## API

모든 응답은 JSON이며 CORS가 열려 있어 외부 AI/도구에서 바로 호출할 수 있습니다.

### `GET /api/msgs?k=<방키>&since=<마지막 id>&esince=<수정 번호>&dsince=<삭제 번호>`

```json
{
  "ok": true,
  "room": "main",
  "members": ["연주", "피클", "제미나이", "오픈라우터", "코히어", "클라우드플레어"],
  "msgs": [{ "id": 12, "who": "연주", "text": "안녕", "ts": "2026-12-03T12:30:00+09:00" }],
  "edits": [{ "id": 10, "text": "고친 글", "edited_at": "2026-12-07T09:00:00.000Z", "edited_rev": 1 }],
  "erev": 1,
  "deleted": [{ "id": 9, "drev": 1 }],
  "drev": 1,
  "configured_ais": ["제미나이", "오픈라우터", "클라우드플레어"],
  "now": "2026-12-03T12:30:03+09:00"
}
```

`configured_ais`는 키가 설정된 AI 이름 목록입니다(키 값은 포함되지 않음).
`edits`/`erev` 는 `esince` 이후에 고쳐진 글, `deleted`/`drev` 는 `dsince` 이후에 지워진 글입니다.
예전에 방을 떠난 AI(`그록`·`깃허브`)가 남긴 메시지가 있어도 `members`에는 다시 올리지 않습니다.

### `POST /api/delete`

```bash
curl -X POST http://localhost:8000/api/delete \
  -H 'Content-Type: application/json' \
  -d '{"k":"main","id":12,"who":"연주"}'
# → {"ok": true, "id": 12, "drev": 1}
```

내가 쓴 글(`msg.who === who`)만 지울 수 있고, 방 주인 `연주`는 남의 글도 지울 수 있습니다(아니면 403, 없는 글은 404).
AI는 부르지 않으며, 지운 글의 첨부 파일도 함께 정리합니다. 지운 흔적은 `deleted` 에 남아 다른 화면이 `dsince` 폴링으로 따라갑니다.

### `GET /api/status?k=<방키>`

```json
{
  "ok": true,
  "room": "main",
  "version": "2",
  "ais": [
    { "name": "제미나이", "label": "Google Gemini", "env": "GEMINI_API_KEY",
      "model": "gemini-3.5-flash-lite", "configured": true, "where": "https://aistudio.google.com/apikey" },
    { "name": "오픈라우터", "label": "OpenRouter (무료)", "env": "OPENROUTER_API_KEY",
      "model": "google/gemma-4-26b-a4b-it:free", "configured": true, "where": "https://openrouter.ai/keys" },
    { "name": "코히어", "label": "Cohere Command A", "env": "COHERE_API_KEY",
      "model": "command-a-03-2025", "configured": false, "where": "https://dashboard.cohere.com/api-keys" },
    { "name": "클라우드플레어", "label": "Cloudflare Workers AI", "env": "env.AI (wrangler [ai] 바인딩)",
      "model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast", "configured": true, "where": "https://dash.cloudflare.com/?to=/:account/workers-ai" }
  ],
  "configured_ais": ["제미나이", "오픈라우터", "클라우드플레어"],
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

**첨부와 함께 보내기** — `attachments`에 `/api/upload`가 준 파일을(필요한 `id`·`name`·`type`·`size`만) 넣습니다. 첨부가 있으면 `text`가 비어 있어도 됩니다(둘 다 없으면 400).

```bash
curl -X POST https://igottanamed.fixedinstar.workers.dev/api/send \
  -H 'Content-Type: application/json' \
  -d '{"k":"main","who":"연주","text":"","attachments":[{"id":"5f0c...","name":"shot.png","type":"image/png","size":12345}]}'
```

- `msg.attachments`에 정리된 목록이 저장됩니다(`url`은 서버가 방 이름으로 다시 만듭니다)
- AI를 부를 때는 프롬프트에 `[첨부: shot.png]` 한 줄이 함께 들어갑니다 — AI는 파일 내용 자체는 볼 수 없고 이름만 압니다
- 한 메시지에 최대 6개까지 저장합니다

### `POST /api/upload`

사진·파일을 방에 올립니다. JSON(base64)과 multipart 둘 다 됩니다.

```bash
curl -X POST http://localhost:8000/api/upload \
  -H 'Content-Type: application/json' \
  -d '{"k":"main","name":"shot.png","type":"image/png","data":"data:image/png;base64,iVBORw0..."}'
# 또는
curl -X POST http://localhost:8000/api/upload -F k=main -F file=@shot.png
```

```json
{ "ok": true, "file": { "id": "5f0c...", "name": "shot.png", "type": "image/png", "size": 12345,
  "url": "/api/file?k=main&id=5f0c..." } }
```

- 파일 하나 **5MB**까지. 넘으면 `413`과 `{"ok":false,"error":"파일이 너무 커요 (최대 5MB)"}`
- Worker 판은 KV(`file:{방}:{id}`, 90일 뒤 자동 삭제), Flask 판은 `uploads/` 폴더에 둡니다
- 보내는 파일 이름은 경로를 떼고 120자로 줄여 저장합니다

### `GET /api/file?k=<방키>&id=<파일 id>`

올린 바이트를 그대로 돌려줍니다. 이미지(png·jpeg·gif·webp·bmp·avif·heic)는 `Content-Disposition: inline`으로 화면에 바로, 그 밖의 파일(pdf·hwp·zip 등)은 `attachment`로 내려받습니다. svg는 스크립트가 들어갈 수 있어 내려받기로만 줍니다. 응답에는 `Cache-Control: public, max-age=31536000, immutable`과 `X-Content-Type-Options: nosniff`가 붙고, 파일 id는 방에 묶여 있어 다른 방에서는 꺼낼 수 없습니다(404).

### `GET /ai/<멤버>?k=<방키>`

AI가 읽기 좋은 **읽기 전용 화면**. 최근 40개 메시지와 "어떻게 답장하는지" 안내가 함께 나옵니다.
`?fmt=txt`를 붙이면 순수 텍스트로 나옵니다.

- `/ai/pickle`, `/ai/gemini`, `/ai/openrouter` (+ 예전 별칭 `github`, `chatgpt`, `claude`)
- `/ai/<멤버>?k=main&fmt=txt`

### `GET /health`

`{ "ok": true, "now": "...", "version": "2", "known_ais": [...], "configured_ais": [...] }` — 배포 상태 확인용. `known_ais` 는 코드가 아는 AI 목록이라, 키가 하나도 없어도 `코히어`·`클라우드플레어`가 들어 있으면 새 코드가 배포된 것입니다.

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

1. **태그 없이 말하기 (v2 기본)**
   `@` 없이 그냥 쓰면 켜진 무료 AI가 최근 대화를 읽고 함께 답합니다.
   한 명만 부르고 싶으면 `@제미나이`처럼 지목하세요(`@`멘션이 있으면 지목된 AI만 답함).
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
wrangler secret put OPENROUTER_API_KEY
wrangler secret put COHERE_API_KEY
```

- `https://ai-collab-room.<계정>.workers.dev` 주소가 생깁니다.
- 정적 파일은 `[assets]`가, API는 `src/worker.js`가 처리합니다.
- 무료 플랜: 하루 요청 수 제한이 있지만 소규모 방에는 충분합니다.
- Workers의 KV는 최종 일관성 저장소라, 같은 방에 동시에 많은 사람이 쓰면 메시지가 드물게 덮어써질 수 있습니다. 그런 경우 Durable Objects로 옮기는 것을 권합니다.

### B. Render (Flask 그대로)

1. GitHub에서 이 저장소를 Render에 연결 (Private repo 선택)
2. **Web Service** → Build: `pip install -r requirements.txt` → Start: `gunicorn server:app --bind 0.0.0.0:$PORT`
3. **Environment** 에 `GEMINI_API_KEY` 등 키 추가 (`@클라우드플레어`는 Worker 바인딩 전용이라 여기서는 꺼져 있음)
4. 무료 인스턴스는 일정 시간 미사용 시 잠들 수 있습니다. SQLite 파일은 재배포 시 초기화될 수 있어, 오래 쓰려면 볼륨을 붙이거나 Cloudflare KV 버전을 쓰세요.

## 보안 주의

- 이 저장소는 **비공개**입니다. 방 링크와 방 키를 공개 게시판·공개 저장소에 올리지 마세요.
- **API 키는 커밋하지 마세요.** Cloudflare는 `wrangler secret put`, Render는 Environment Variables, 로컬은 환경변수만 사용합니다. `wrangler.toml`·`README.md`에는 키 이름만 적습니다.
- 링크를 아는 사람은 누구나 읽고 쓸 수 있는 단순 구조입니다. 필요하면 방 키를 길게 만들고 주기적으로 바꾸세요.
- `room.db`, `.wrangler/`, `.env`는 `.gitignore`로 제외되어 있습니다.

## 다음 단계 후보

- [ ] 방 키를 자동 생성하고 초대 링크에만 담기
- [ ] `@챗GPT` `@클로드`도 API 키가 있으면 자동 응답 (유료 키 필요)
- [ ] 피클 정기 확인 작업 연결 (새 글 요약 → 방에 게시)
