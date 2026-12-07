"""AI 협업실 · 각 AI가 '읽을 대화 구간'을 고르는지 검사한다.

한도에 걸려 잠깐 빠졌던 AI가 돌아왔을 때, 자기가 마지막으로 말한 시점부터의 대화를
빠짐없이 읽고 답해야 한다(연주 님 요청 '다읽었으면해').

사용법:
  python3 tests/test_history_window.py

검사 방식:
  worker.js 안의 '읽을 대화 고르기' 구역(historyFor 함수와 CONTEXT_LIMIT·HISTORY_MAX_* 상수)을
  소스에서 그대로 잘라 quickjs 로 실행한다. 실제 배포될 코드를 돌리는 것이 목적이다.
  apiSend 가 방 전체를 넘기는지는 소스로 확인한다.

quickjs 가 없으면:  pip install quickjs
"""
import json
import os
import sys

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
WORKER = os.path.join(os.path.dirname(HERE), "src", "worker.js")

START = "/* ------------------------------------------------ 읽을 대화 고르기 */"
END = "function buildPrompt("

FAILS = []


def load_section():
    with open(WORKER, encoding="utf-8") as f:
        src = f.read()
    i = src.index(START)
    j = src.index(END, i)
    section = src[i:j]
    if "function historyFor(" not in section:
        raise SystemExit("worker.js 에서 historyFor 함수를 찾지 못했어요.")
    # 상수는 구역 밖(파일 위쪽)에 있으므로 함께 넣어 준다.
    consts = []
    for name in ("CONTEXT_LIMIT", "HISTORY_MAX_MSGS", "HISTORY_MAX_CHARS"):
        k = src.index(f"const {name} = ")
        end = src.index(";", k)
        consts.append(src[k:end + 1])
    return src, "\n".join(consts) + "\n" + section


def msgs(n, speak_at=None, speaker="피클", text="안녕"):
    """n개 메시지. speak_at 에 해당하는 인덱스들만 speaker 가 말한다."""
    speak_at = set(speak_at or [])
    return [{"who": speaker if i in speak_at else "연주", "text": f"{text}{i}"} for i in range(n)]


def main():
    src, section = load_section()
    ctx = quickjs.Context()
    ctx.eval(section)
    ctx.eval(
        """
        function __h(name, arr) { return JSON.stringify(historyFor(name, arr)); }
        function __mk(n, speaker, indices, len) {
          var out = [];
          for (var i = 0; i < n; i++) {
            out.push({ who: indices.indexOf(i) >= 0 ? speaker : "연주",
                       text: new Array(len + 1).join("가") });
          }
          return out;
        }
        """
    )

    def run(name, arr):
        return json.loads(ctx.eval(f"__h({name!r}, {json.dumps(arr, ensure_ascii=False)})"))

    # 1) 한참 전(마지막 발언 = 10번째, 전체 50개)에 말했으면 그 시점부터 끝까지
    arr = msgs(50, speak_at=[10, 20, 30], speaker="오픈라우터")
    got = run("오픈라우터", arr)
    who = [m["who"] for m in got]
    if who[0] != "오픈라우터":
        FAILS.append("자기 마지막 발언(30)부터 읽지 않았어요")
    if len(got) != 20:
        FAILS.append(f"마지막 발언 이후 전부를 읽지 않았어요 (기대 20개, 실제 {len(got)}개)")
    if got[-1]["text"] != "안녕49":
        FAILS.append("가장 최근 메시지가 빠졌어요")

    # 2) 최근에 말했어도 최소 15개는 맥락으로 본다
    arr = msgs(50, speak_at=[48], speaker="오픈라우터")
    got = run("오픈라우터", arr)
    if len(got) != 15:
        FAILS.append(f"최소 {15}개 맥락이 보장되지 않았어요 ({len(got)}개)")
    if [m["who"] for m in got][0] != "연주":
        FAILS.append("최소 맥락 구간이 자기 발언에서 잘렸어요")

    # 3) 한 번도 말한 적이 없으면 처음부터
    arr = msgs(50, speak_at=[])
    got = run("코히어", arr)
    if len(got) != 50 or got[0]["text"] != "안녕0":
        FAILS.append(f"발언 이력이 없으면 처음부터 읽어야 해요 ({len(got)}개)")

    # 4) 빈 방
    if run("제미나이", []) != []:
        FAILS.append("빈 방에서 빈 배열이 아니에요")

    # 5) 메시지 수 상한(100) — 마지막 발언이 0번이어도 최근 100개 + 생략 안내
    arr = msgs(300, speak_at=[0], speaker="제미나이")
    got = run("제미나이", arr)
    if len(got) > 101:
        FAILS.append(f"메시지 상한을 넘었어요 ({len(got)}개)")
    if got[0]["who"] != "(안내)" or "생략" not in got[0]["text"]:
        FAILS.append("앞부분을 생략했는데 안내가 없어요")
    if got[-1]["text"] != "안녕299":
        FAILS.append("상한을 걸면서 최근 메시지가 빠졌어요")

    # 6) 글자 수 상한(20,000자) — 길고 많은 메시지
    arr = json.loads(ctx.eval('JSON.stringify(__mk(300, "피클", [], 1000))'))
    got = run("피클", arr)  # 자기 발언이 하나도 없어 전체를 보려는 경우
    total = sum(len(m["text"]) + len(m["who"]) + 2 for m in got)
    if total > 20500:
        FAILS.append(f"글자 수 상한을 넘었어요 ({total}자)")
    if not got or len(got[-1]["text"]) != 1000 or got[-1]["who"] != "연주":
        FAILS.append("글자 상한에서 최근 메시지가 빠졌어요")

    # 7) 원본 배열을 건드리지 않는다
    arr = msgs(20, speak_at=[5], speaker="오픈라우터")
    before = json.dumps(arr, ensure_ascii=False)
    run("오픈라우터", arr)
    if json.dumps(arr, ensure_ascii=False) != before:
        FAILS.append("historyFor 가 원본 메시지 배열을 바꿨어요")

    # 8) apiSend 가 방 전체를 넘기는지 (소스 확인)
    if "room.msgs.map((m) => ({" not in src:
        FAILS.append("apiSend 가 방 전체를 넘기지 않아요(최근 15개만 자르는 듯)")
    if "generateReplies(env, k, who, promptText, pending, allHistory)" not in src:
        FAILS.append("generateReplies 에 전체 대화(allHistory)를 넘기지 않아요")
    if "historyFor(name, allMsgs)" not in src:
        FAILS.append("askProvider 가 AI 별 historyFor 를 쓰지 않아요")

    print("— 예시 —")
    for label, arr, who in [
        ("50개 중 30번째에 마지막 발언", msgs(50, speak_at=[10, 20, 30], speaker="오픈라우터"), "오픈라우터"),
        ("50개 중 발언 없음", msgs(50, speak_at=[], speaker="코히어"), "코히어"),
        ("300개 중 0번째에 마지막 발언", msgs(300, speak_at=[0], speaker="제미나이"), "제미나이"),
    ]:
        rows = run(who, arr)
        print(f"  {label}: {len(rows)}개 읽음 · 첫 줄 = {rows[0]['who']}: {rows[0]['text'][:24]}")

    if FAILS:
        print("\n실패:")
        for f in FAILS:
            print("  ✗", f)
        return 1
    print("\n통과 · 검사 8종")
    return 0


if __name__ == "__main__":
    sys.exit(main())
