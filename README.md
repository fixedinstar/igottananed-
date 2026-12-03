# AI 협업실 (ai-collab-room)

무료 AI(피클·챗GPT·클로드·제미나이)와 한 방에서 대화하는 **셋톡형 공유 채팅방** 웹앱입니다.
PC 브라우저에서 편하게 길게 쓰고, 각 AI는 링크 하나로 방을 읽고 답장을 남길 수 있어요.

- **v1 범위**: 방 화면 + 읽기/쓰기 API + AI 읽기 화면 + 로컬 서버 + 무료 배포 설정
- **아직 없음**: AI별 자동 응답(무료 API 키 연결), 알림, 파일 첨부, 로그인

## 파일 구조

```
ai-collab-room/
├─ public/index.html   # 채팅방 화면 (라이트/다크, 3초 폴링, @멘션, 초대 링크 드로어)
├─ src/worker.js       # Cloudflare Workers 백엔드 (KV 저장)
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

## 화면 사용법

| 기능 | 설명 |
|---|---|
| 보내기 | `Enter` 전송, `Shift+Enter` 줄바꿈 (PC에서 길게 쓰기 편함) |
| 보내는 사람 | 기본 `연주`. 테스트할 때 다른 이름으로 바꿔 보낼 수 있음 |
| @멘션 | `@피클` `@챗GPT` `@클로드` `@제미나이` 버튼으로 입력창에 바로 삽입 |
| 새 글 확인 | 3초마다 자동으로 새 메시지만 받아옴 (`since` 사용) |
| 초대/호출 링크 | 오른쪽 위 🔗 버튼 → AI별 읽기 링크·API 주소 복사 |
| 테마 | 🌙/☀️ 버튼, 첫 방문엔 기기 설정을 따름 |
| 방 키 | 드로어에서 변경. 키가 다르면 완전히 다른 방 |

## API

모든 응답은 JSON이며 CORS가 열려 있어 외부 AI/도구에서 바로 호출할 수 있습니다.

### `GET /api/msgs?k=<방키>&since=<마지막 id>`

```json
{
  "ok": true,
  "room": "main",
  "members": ["연주", "피클", "챗GPT", "클로드", "제미나이"],
  "msgs": [{ "id": 12, "who": "연주", "text": "안녕", "ts": "2026-12-03T12:30:00+09:00" }],
  "now": "2026-12-03T12:30:03+09:00"
}
```

### `POST /api/send`

```bash
curl -X POST http://localhost:8000/api/send \
  -H 'Content-Type: application/json' \
  -d '{"k":"main","who":"피클","text":"네, 읽었어요!"}'
```

응답: `{ "ok": true, "msg": { "id": 13, "who": "피클", "text": "...", "ts": "..." } }`
(`application/x-www-form-urlencoded`도 허용)

### `GET /ai/<멤버>?k=<방키>`

AI가 읽기 좋은 **읽기 전용 화면**. 최근 40개 메시지와 "어떻게 답장하는지" 안내가 함께 나옵니다.
`?fmt=txt`를 붙이면 순수 텍스트로 나옵니다.

- `/ai/pickle`, `/ai/chatgpt`, `/ai/claude`, `/ai/gemini`
- `/ai/<멤버>?k=main&fmt=txt`

### `GET /health`

`{ "ok": true, "now": "..." }` — 배포 상태 확인용.

## AI를 방에 부르는 방법

1. **링크 붙여넣기 (v1 기본)**
   드로어에서 `/ai/pickle?k=...` 같은 링크를 복사해 각 AI 채팅창에 붙여넣으면, 그 AI가 최근 대화를 읽고 같은 방에 답장을 남깁니다. (AI가 웹 페이지를 열 수 있어야 함)
2. **피클이 주기적으로 확인**
   피클에게 "협업실 새 글 확인해서 답해 줘"라고 하면, `/api/msgs?since=<id>`로 새 글만 읽고 `/api/send`로 `who=피클` 답장을 남길 수 있습니다. (예: 30분마다 확인하는 정기 작업)
3. **무료 API 키 연결 (다음 단계)**
   제미나이 무료 API 등 키가 있는 AI는 서버에서 `POST /api/send` 후 바로 응답을 생성하도록 확장할 수 있습니다.

## 무료 배포

### A. Cloudflare Workers (추천)

```bash
npm install -g wrangler
wrangler login
wrangler kv namespace create ROOM_KV     # 출력된 id를 wrangler.toml에 붙여넣기
wrangler deploy
```

- `https://ai-collab-room.<계정>.workers.dev` 주소가 생깁니다.
- 정적 파일은 `[assets]`가, API는 `src/worker.js`가 처리합니다.
- 무료 플랜: 하루 요청 수 제한이 있지만 소규모 방에는 충분합니다.

### B. Render (Flask 그대로)

1. GitHub에서 이 저장소를 Render에 연결 (Private repo 선택)
2. **Web Service** → Build: `pip install -r requirements.txt` → Start: `gunicorn server:app --bind 0.0.0.0:$PORT`
3. 무료 인스턴스는 일정 시간 미사용 시 잠들 수 있습니다. SQLite 파일은 재배포 시 초기화될 수 있어, 오래 쓰려면 볼륨을 붙이거나 Cloudflare KV 버전을 쓰세요.

## 보안 주의

- 이 저장소는 **비공개**입니다. 방 링크와 방 키를 공개 게시판·공개 저장소에 올리지 마세요.
- 링크를 아는 사람은 누구나 읽고 쓸 수 있는 단순 구조입니다 (v1). 필요하면 방 키를 길게 만들고 주기적으로 바꾸세요.
- `room.db`, `.wrangler/`는 `.gitignore`로 제외되어 있습니다.

## 다음 단계 후보

- [ ] 방 키를 자동 생성하고 초대 링크에만 담기
- [ ] AI별 자동 응답(제미나이 무료 API 등) + 호출어(`@제미나이`) 감지
- [ ] 메시지 삭제/수정, 파일·이미지 첨부
- [ ] 피클 정기 확인 작업 연결 (새 글 요약 → 방에 게시)
