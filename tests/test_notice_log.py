"""AI 협업실 · 공지 체크는 방 대화가 아니라 각 AI의 개인 로그에만 남는지 검사한다.

연주 님 요청(2026-12-18):
  "각자의 로그에 남기는 거야. 알지? 보여질 필요없어."

1) runNoticeCheck 가 appendMessages 로 방에 글을 올리지 않고 room.logs[이름] 에만 쌓는지
2) buildPrompt 가 그 AI의 로그만 넣고, 다른 AI 로그는 넣지 않는지 (worker.js 코드를 quickjs 로 실행)
3) apiSend 가 방 로그를 답장 생성에 넘기는지, /api/logs 로 확인만 할 수 있는지
4) 화면 안내 문구가 '각자 자기 로그' 기준으로 바뀌었는지

사용법:
  python3 tests/test_notice_log.py

quickjs 가 없으면:  pip install quickjs
"""
import os
import re
import sys

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKER = os.path.join(ROOT, "src", "worker.js")
PAGE = os.path.join(ROOT, "public", "index.html")
MINI = os.path.join(ROOT, "..", "..", "mini-apps", "ai-collab-room", "index.html")
OFFICE = os.path.join(ROOT, "..", "..", "mini-apps", "office-hub", "index.html")

FAILS = []


def check(cond, label, detail=""):
    if cond:
        print("  ok  ", label)
    else:
        print("  FAIL", label, detail)
        FAILS.append(label)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def body_of(src, sig):
    """시그니처(sig)부터 다음 줄 '}' 까지 — 함수 본문."""
    i = src.index(sig)
    j = src.index("\n}\n", i)
    return src[i:j]


def main():
    src = read(WORKER)

    print("[1] runNoticeCheck 는 방 글이 아니라 개인 로그에 남긴다")
    rnc = body_of(src, "async function runNoticeCheck(")
    check("appendMessages" not in rnc, "방 메시지(appendMessages)에 올리지 않는다")
    check("freshRoom.logs[r.who]" in rnc and "slice(-MAX_LOGS_PER_AI)" in rnc,
          "room.logs[이름] 에 쌓는다")
    check('kind: "notice"' in rnc, "로그 종류는 notice")
    check("freshRoom.last_notice_check = at" in rnc, "마지막 체크 시각 갱신")
    check("return { ok: true, count: valid.length" in rnc, "남긴 개수(count)만 돌려준다")
    check("formatMyLogsBlock(name, allLogs[name])" in rnc, "체크 때 자기 로그를 함께 읽는다")
    check("allLogs[name]" in rnc, "자기 로그만 본다")

    print("[2] buildPrompt — 자기 로그만, 있을 때만")
    seg = src[src.index("function formatNoticesBlock("):src.index("function cleanReply(")]
    ctx = quickjs.Context()
    ctx.eval(seg)
    ctx.eval(
        """
        function __p(history, who, text, name, notices, myLogs) {
          return buildPrompt(history, who, text, name, notices, myLogs);
        }
        """
    )
    import json
    hist = [{"who": "연주", "text": "오늘 뭐 하지"}]
    notices = [{"text": "매주 월요일 오전 회의", "who": "연주"}]
    my = [{"at": "2026-12-18T00:00:00.000Z", "kind": "notice", "text": "월요일 회의는 꼭 챙긴다"}]
    p = json.loads(json.dumps(ctx.eval(
        "__p(%s, '연주', '공지 뭐였지?', '제미나이', %s, %s)"
        % (json.dumps(hist), json.dumps(notices, ensure_ascii=False), json.dumps(my, ensure_ascii=False))
    )))
    check("제미나이의 내 로그" in p, "그 AI 이름의 내 로그 블록이 들어간다")
    check("월요일 회의는 꼭 챙긴다" in p, "로그 문장이 프롬프트에 들어간다")
    check("2026-12-18" in p and "공지 체크" in p, "언제·무슨 기록인지 함께 보인다")
    check("매주 월요일 오전 회의" in p, "공지사항(Notice) 블록도 그대로")
    p2 = ctx.eval("__p([], '연주', '안녕', '코히어', [], [])")
    check("내 로그" not in p2, "로그가 없으면 내 로그 블록을 넣지 않는다")
    many = [{"at": "2026-12-01T00:00:00.000Z", "kind": "notice", "text": "기록%d" % i} for i in range(20)]
    b = ctx.eval("formatMyLogsBlock('코히어', %s)" % json.dumps(many, ensure_ascii=False))
    check(b.count("- ") == 8, "최근 8개만 프롬프트에 넣는다", b.count("- "))
    check("기록19" in b and "기록0" not in b, "가장 최근 기록이 들어간다")

    print("[3] apiSend·askProvider — 방 로그를 답장에 넘긴다")
    check("generateReplies(env, k, who, promptText, pending, allHistory, roomNotices, roomLogs)" in src,
          "generateReplies 에 roomLogs 를 넘긴다")
    check("const roomLogs = room.logs && typeof room.logs === \"object\" ? room.logs : {};" in src,
          "room.logs 를 읽는다")
    ask = body_of(src, "function askProvider(")
    check("logs[name]" in ask and "buildPrompt(history, who, text, name, notices, myLogs)" in ask,
          "askProvider 는 그 AI 로그만 buildPrompt 에 넘긴다")
    check('path === "/api/logs"' in src and "async function apiLogs(" in src,
          "/api/logs 확인용 라우트")
    msgs_api = body_of(src, "async function apiMsgs(")
    check("logs" not in msgs_api, "/api/msgs(화면 폴링)에는 로그를 싣지 않는다 — 안 보임")

    print("[4] 화면 안내 문구")
    for label, path in (("웹앱", PAGE), ("AI 협업실 미니앱", MINI), ("사옥 미니앱", OFFICE)):
        if not os.path.exists(path):
            print("  skip ", label, "파일 없음")
            continue
        page = read(path)
        check("자기 로그에 공지 확인 기록" in page, "%s: 자기 로그 안내 문구" % label)
        check("자동으로 공지 체크 로그를 남깁니다" not in page, "%s: 방에 로그를 남긴다는 옛 문구 제거" % label)

    print()
    if FAILS:
        print("RESULT: FAIL (%d)" % len(FAILS))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
