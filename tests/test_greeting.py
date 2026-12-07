"""AI 협업실 · 아침 인사 규칙 검사 (한국 시간 08:00).

연주 님 요청(2026-12-07, 방 #163):
  "@피클 애들 응답시 오전 8시 이후 첫 응답에는 안녕하세요. 좋은 아침입니다와 같은 인사문구 넣어주고.
   그 후에는 안녕하세요 제외시켜."

worker.js 의 인사 규칙 함수(greetingRule·spokeSinceMorning)를 소스에서 그대로 잘라 quickjs 로 돌리고,
AI 호출 경로에 실제로 붙는지도 소스로 확인한다.

사용법:
  python3 tests/test_greeting.py
  (quickjs 필요: pip install quickjs)
"""
import json
import os
import sys

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKER = os.path.join(ROOT, "src", "worker.js")
PAGE = os.path.join(ROOT, "public", "index.html")

START = "/* ------------------------------------------------ 아침 인사 규칙 */"
END = "/* ------------------------------------------------ 메시지 수정 */"

FAILS = []


def check(cond, label, detail=""):
    if cond:
        print("  ok  ", label)
    else:
        print("  FAIL", label, detail)
        FAILS.append(label)


def load_worker():
    with open(WORKER, encoding="utf-8") as f:
        src = f.read()
    section = src[src.index(START):src.index(END, src.index(START))]
    if "function greetingRule(" not in section or "function spokeSinceMorning(" not in section:
        raise SystemExit("worker.js 에서 greetingRule/spokeSinceMorning 를 찾지 못했어요.")
    return src, section


def msg(who, ts, text="답"):
    return {"who": who, "text": text, "ts": ts}


def main():
    src, section = load_worker()
    ctx = quickjs.Context()
    ctx.eval(section)
    ctx.eval(
        """
        function __rule(name, msgs, at) { return JSON.stringify(greetingRule(name, msgs, at)); }
        function __spoke(name, msgs, at) { return spokeSinceMorning(name, msgs, at) ? 1 : 0; }
        function __kst(at) { return JSON.stringify(kstStamp(at)); }
        """
    )

    def rule(name, msgs, at):
        return json.loads(ctx.eval("__rule(%s, %s, %s)" % (
            json.dumps(name), json.dumps(msgs), json.dumps(at))))

    def spoke(name, msgs, at):
        return ctx.eval("__spoke(%s, %s, %s)" % (
            json.dumps(name), json.dumps(msgs), json.dumps(at))) == 1

    # 한국 시간 기준 시각 (UTC+9)
    AT_0759 = "2026-12-06T22:59:00.000Z"   # 12-07 07:59 KST
    AT_0800 = "2026-12-06T23:00:00.000Z"   # 12-07 08:00 KST
    AT_0830 = "2026-12-06T23:30:00.000Z"   # 12-07 08:30 KST
    AT_1530 = "2026-12-07T06:30:00.000Z"   # 12-07 15:30 KST
    MSG_0750 = "2026-12-06T22:50:00.000Z"  # 12-07 07:50 KST
    MSG_0810 = "2026-12-06T23:10:00.000Z"  # 12-07 08:10 KST
    MSG_YDAY = "2026-12-06T00:10:00.000Z"  # 12-06 09:10 KST (어제)

    print("[1] 한국 시간 변환")
    k = json.loads(ctx.eval("__kst(%s)" % json.dumps(AT_0830)))
    check(k["date"] == "2026-12-07" and k["hour"] == 8 and k["minute"] == 30, "08:30 KST 를 8시 30분으로 읽는다", k)
    k = json.loads(ctx.eval("__kst(%s)" % json.dumps("2026-12-07T15:05:00.000Z")))
    check(k["date"] == "2026-12-08" and k["hour"] == 0, "UTC 15:05 는 다음 날 00:05 KST", k)

    print("[2] 오전 8시 전 — 인사 없이")
    r = rule("제미나이", [], AT_0759)
    check(r["greet"] is False and r["reason"] == "before-eight", "07:59 에는 인사하지 않는다", r)
    check("안녕하세요" in r["instruction"] and "인사말" in r["instruction"], "8시 전 지시에 인사 빼기가 들어 있다", r["instruction"])
    check("안녕하세요, 대표님. 좋은 아침입니다." not in r["instruction"], "8시 전 지시에는 아침 인사 문구를 넣지 말라고만 한다", r["instruction"])

    print("[3] 8시 이후 첫 답 — 아침 인사")
    r = rule("제미나이", [], AT_0800)
    check(r["greet"] is True and r["reason"] == "first-after-eight", "08:00 정각부터 인사한다", r)
    check("안녕하세요, 대표님. 좋은 아침입니다." in r["instruction"], "지시에 아침 인사 예시가 들어 있다")
    check("한 문장" in r["instruction"] or "한 번" in r["instruction"], "인사는 한 번만이라고 알려 준다")

    print("[4] 8시 전에 말했던 AI도 8시 이후 첫 답에는 인사한다")
    msgs = [msg("제미나이", MSG_0750), msg("연주", MSG_0750)]
    r = rule("제미나이", msgs, AT_0830)
    check(r["greet"] is True, "07:50 답은 오늘 아침 인사로 치지 않는다", r)

    print("[5] 8시 이후 이미 말한 AI는 인사를 뺀다")
    msgs = [msg("제미나이", MSG_0810, "안녕하세요, 대표님. 좋은 아침입니다. 본론입니다.")]
    r = rule("제미나이", msgs, AT_1530)
    check(r["greet"] is False and r["reason"] == "already-greeted", "08:10 에 말했으면 15:30 답은 인사 없이", r)
    check("안녕하세요" in r["instruction"] and "이미 인사했어" in r["instruction"], "이미 인사했다고 알려 준다", r["instruction"])

    print("[6] 다른 AI의 말은 내 인사에 영향 없다")
    msgs = [msg("오픈라우터", MSG_0810)]
    r = rule("제미나이", msgs, AT_1530)
    check(r["greet"] is True, "오픈라우터만 말했으면 제미나이는 아직 첫 답", r)

    print("[7] 오류·한도 안내는 '말한 것'으로 치지 않는다")
    err = [msg("제미나이", MSG_0810, "제미나이 응답을 가져오지 못했어요. (HTTP 500)")]
    check(spoke("제미나이", err, AT_1530) is False, "오류 안내는 말한 것으로 안 센다")
    check(rule("제미나이", err, AT_1530)["greet"] is True, "오류 뒤 첫 정상 답에는 인사를 넣는다")
    quota = [msg("제미나이", MSG_0810, "오늘 무료 한도를 다 썼어요. 한국 시간 오후 5시쯤 풀릴 예정이니 그때 다시 뵙겠습니다!")]
    check(rule("제미나이", quota, AT_1530)["greet"] is True, "한도 안내 뒤 첫 정상 답에도 인사를 넣는다")
    nodata = [msg("제미나이", MSG_0810, "아직 GEMINI_API_KEY가 설정되지 않아 답장할 수 없어요.")]
    check(rule("제미나이", nodata, AT_1530)["greet"] is True, "키 없음 안내도 말한 것으로 안 센다")

    print("[8] 어제 말은 오늘 아침 인사에 영향 없다")
    msgs = [msg("제미나이", MSG_YDAY)]
    r = rule("제미나이", msgs, AT_0830)
    check(r["greet"] is True, "어제 09:10 답은 오늘과 상관없다", r)

    print("[9] 하루가 바뀌면 다시 인사한다 (자정 뒤 8시부터)")
    msgs = [msg("제미나이", MSG_0810), msg("제미나이", "2026-12-07T10:00:00.000Z")]  # 12-07 19:00 KST
    r = rule("제미나이", msgs, "2026-12-07T23:30:00.000Z")  # 12-08 08:30 KST
    check(r["greet"] is True, "다음 날 8시 이후 첫 답은 다시 인사", r)
    r = rule("제미나이", msgs, "2026-12-07T22:30:00.000Z")  # 12-08 07:30 KST
    check(r["greet"] is False, "다음 날 8시 전에는 인사 없이", r)

    print("[10] 메시지 목록이 없거나 이상해도 견딘다")
    for bad in ([], None, [None, {}], [{"who": "제미나이"}, {"who": "제미나이", "ts": "이상한 값"}]):
        try:
            r = rule("제미나이", bad if bad is not None else [], AT_1530)
            ok = r["greet"] is True
        except Exception as exc:  # noqa: BLE001
            ok = False
            print("   ", exc)
        check(ok, "이상한 대화 목록에서도 첫 답으로 본다 (%r)" % (bad,))
    check(ctx.eval("__spoke('제미나이', [], %s)" % json.dumps(AT_1530)) == 0, "빈 목록은 말한 적 없음")

    print("[11] AI 호출 경로에 실제로 붙는다")
    ask = src[src.index("function askProvider("):]
    ask = ask[:ask.index("async function generateReplies(")]
    check("greetingRule(name, allMsgs, nowIso())" in ask, "askProvider 가 인사 규칙을 계산한다")
    check('SYSTEM_PROMPT.replace("{name}", name) + "\\n\\n" + rule.instruction' in ask,
          "system 프롬프트 뒤에 인사 지시를 붙인다")
    check('const BUILD = "2026-12-07-greet-del-2"' in src, "BUILD 2026-12-07-greet-del-2")
    check('greeting: "kst-08:00-first-reply"' in src, "/health 에 인사 규칙 표시")

    print("[12] Flask(로컬) 판에도 같은 규칙")
    with open(os.path.join(ROOT, "server.py"), encoding="utf-8") as f:
        flask_src = f.read()
    check("def greeting_instruction(" in flask_src, "server.py 에 greeting_instruction")
    check("greeting_instruction(room, name)" in flask_src, "답장 만들 때 인사 지시를 붙인다")
    check("GREETING_START_HOUR = 8" in flask_src, "8시 기준")

    print()
    if FAILS:
        print("RESULT: FAIL (%d)" % len(FAILS))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
