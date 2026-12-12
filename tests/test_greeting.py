"""AI 협업실 · 아침 인사 규칙이 남아 있지 않은지 검사.

연주 님 요청(2026-12-12):
  "협업실 애들 인사문구 없애줘. 세팅값 없게 해."

2026-12-07 에 넣었던 아침 인사 규칙(한국 시간 08:00 이후 첫 답에 인사, 그 뒤에는 빼기)을
Workers 판(src/worker.js)과 Flask 판(server.py)에서 모두 걷어냈다.
이 검사는 그 규칙과 관련 세팅(인사 지시·추적 상태·/health 표시)이 다시 들어오지 않았는지 본다.
빠져 있어야 할 것만 확인하므로 quickjs 같은 추가 설치는 필요 없다.

사용법:
  python3 tests/test_greeting.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKER = os.path.join(ROOT, "src", "worker.js")
SERVER = os.path.join(ROOT, "server.py")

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


def main():
    worker = read(WORKER)
    flask = read(SERVER)

    print("[1] Workers 판에 인사 규칙·세팅이 없다")
    for token in ("greetingRule", "spokeSinceMorning", "greeting_instruction", "GREETING_START_HOUR",
                  "GREETING_SAMPLE", "kstMorningMs", "kstStamp", "AI_NOTICE_RE"):
        check(token not in worker, "worker.js 에 %s 없음" % token)
    check('greeting:' not in worker, "/health 에 greeting 세팅을 싣지 않는다")
    check("[인사 규칙]" not in worker, "worker.js 에 인사 규칙 프롬프트 지시가 없다")
    check("좋은 아침입니다" not in worker, "worker.js 에 아침 인사 예시 문구가 없다")

    print("[2] Workers 판 AI 호출은 기본 프롬프트 그대로")
    ask = worker[worker.index("function askProvider("):]
    ask = ask[:ask.index("async function generateReplies(")]
    check('const system = SYSTEM_PROMPT.replace("{name}", name);' in ask,
          "askProvider 는 SYSTEM_PROMPT 만으로 system 을 만든다")
    check("instruction" not in ask, "system 뒤에 인사 지시를 덧붙이지 않는다")

    print("[3] Flask 판에도 인사 규칙·세팅이 없다")
    for token in ("greeting_instruction", "GREETING_START_HOUR", "GREETING_SAMPLE", "AI_NOTICE_RE"):
        check(token not in flask, "server.py 에 %s 없음" % token)
    check("[인사 규칙]" not in flask, "server.py 에 인사 규칙 프롬프트 지시가 없다")
    check("좋은 아침입니다" not in flask, "server.py 에 아침 인사 예시 문구가 없다")
    check("system = SYSTEM_PROMPT.format(name=name)" in flask
          and "SYSTEM_PROMPT.format(name=name) +" not in flask,
          "server.py 는 SYSTEM_PROMPT 만으로 system 을 만든다")

    print("[4] 배포 확인용 BUILD 는 새 빌드")
    check('const BUILD = "2026-12-12-greet-removed"' in worker, "BUILD 2026-12-12-greet-removed")

    print("[5] 없애면 안 되는 것은 그대로")
    check("function quotaNotice(" in worker, "무료 한도 마지막 인사(quotaNotice)는 남아 있다")
    check("QUOTA_SAY" in worker, "AI 별 한도 안내 문구는 남아 있다")
    check("function historyFor(" in worker, "빠졌다 돌아온 AI가 대화를 다시 읽는 기능은 남아 있다")
    check("function applyEdit(" in worker and "function applyDelete(" in worker or "apiDelete" in worker,
          "수정·삭제 기능은 남아 있다")
    check("edit: true" in worker and "delete: true" in worker, "/health 의 edit·delete 표시는 그대로")
    check("def reply_in_background(" in flask, "Flask 판 답장 경로는 그대로")

    print()
    if FAILS:
        print("RESULT: FAIL (%d)" % len(FAILS))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
