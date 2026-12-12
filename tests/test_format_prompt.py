"""AI 협업실 · 답변을 문단·줄바꿈으로 나눠 쓰는지 검사한다.

연주 님 요청(2026-12-12):
  "협업실 대답할 때 문장을 붙여서 대답하니 읽기 불편해.
   내용에 맞게 문단을 나누거나 줄바꿈 및 엔터가 필요해."

1) Workers 판(src/worker.js)과 Flask 판(server.py)의 SYSTEM_PROMPT 가
   문단 나누기·빈 줄(엔터 두 번)·항목 줄을 분명히 지시하는지
2) 답을 다듬는 cleanReply 가 줄바꿈과 빈 줄을 지우지 않는지 (worker.js 코드를 quickjs 로 실행)
3) 말풍선 CSS 가 white-space:pre-wrap 이라 실제 줄바꿈이 화면에 그대로 보이는지
   (worker.js 읽기 화면 .line, public/index.html .bubble, 미니앱 office-hub .bubble)

사용법:
  python3 tests/test_format_prompt.py

quickjs 가 없으면:  pip install quickjs
"""
import os
import re
import sys

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKER = os.path.join(ROOT, "src", "worker.js")
SERVER = os.path.join(ROOT, "server.py")
PAGE = os.path.join(ROOT, "public", "index.html")
# 미니앱은 저장소 밖(작업 공간)에 있다 — 없으면 건너뛴다.
MINI = os.path.join(ROOT, "..", "..", "mini-apps", "office-hub", "index.html")

FAILS = []
SKIPS = []


def check(cond, label, detail=""):
    if cond:
        print("  ok  ", label)
    else:
        print("  FAIL", label, detail)
        FAILS.append(label)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def slice_between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def prompt_tokens_ok(prompt, label, raw=None):
    """두 판 모두에 있어야 하는 지시."""
    check("{name}" in (raw if raw is not None else prompt), "%s: {name} 자리를 남긴다" % label)
    check("6문장 이내" in prompt, "%s: 6문장 이내 기조는 그대로" % label)
    check("한국어" in prompt, "%s: 한국어로 답한다" % label)
    check("문단" in prompt and "나눠" in prompt, "%s: 내용에 맞게 문단을 나누라고 지시" % label)
    check("빈 줄" in prompt and "엔터 두 번" in prompt, "%s: 문단 사이 빈 줄(엔터 두 번)" % label)
    check("새 줄" in prompt, "%s: 나열은 항목마다 새 줄" % label)
    check("마크다운" in prompt, "%s: 마크다운 기호를 쓰지 않는다" % label)
    check("한 덩어리" in prompt, "%s: 한 덩어리로 붙이지 말라고 지시" % label)


def main():
    worker = read(WORKER)
    flask = read(SERVER)

    print("[1] Workers 판 SYSTEM_PROMPT")
    js_prompt = slice_between(worker, "const SYSTEM_PROMPT =", "export default {")
    ctx = quickjs.Context()
    ctx.eval(js_prompt)
    raw_js_prompt = ctx.eval("SYSTEM_PROMPT")
    prompt = ctx.eval('SYSTEM_PROMPT.replace("{name}", "제미나이")')
    prompt_tokens_ok(prompt, "worker.js", raw_js_prompt)
    check("{" not in prompt, "worker.js: {name} 이 실제 이름으로 바뀐다", prompt[:40])

    print("[2] Flask 판 SYSTEM_PROMPT")
    py_prompt = slice_between(flask, "SYSTEM_PROMPT = (", "app = Flask(")
    py_prompt = py_prompt[: py_prompt.index("\n)") + 2]
    # 문자열만 이어 붙인 블록이라 값으로 만들 수 있다.
    local = {}
    exec(py_prompt, {}, local)  # noqa: S102 — 저장소 안의 고정된 상수 블록
    flask_raw = local["SYSTEM_PROMPT"]
    flask_prompt = flask_raw.format(name="제미나이")
    prompt_tokens_ok(flask_prompt, "server.py", flask_raw)
    check("{" not in flask_prompt, "server.py: {name} 이 실제 이름으로 바뀐다", flask_prompt[:40])

    print("[3] cleanReply 는 줄바꿈·빈 줄을 지우지 않는다 (worker.js 실행)")
    ctx.eval("const REPLY_MAX = 2000;")
    ctx.eval(slice_between(worker, "function escapeRegExp(", "async function postJson("))
    sample = "제미나이: 첫 문단은 요점 한 문장이야.\n\n둘째 문단은 근거를 적어.\n• 확인할 것 1\n• 확인할 것 2"
    out = str(ctx.eval("cleanReply('제미나이', %r)" % sample))
    check("제미나이:" not in out, "이름 접두어는 뺀다", out[:20])
    check("\n\n" in out, "빈 줄이 남는다", repr(out[:40]))
    check(out.count("\n") == 4, "줄바꿈 4개(문단 사이 1 + 항목 2 + 문단 사이 1)가 그대로", repr(out))

    print("[4] 말풍선 CSS — white-space:pre-wrap")
    line_css = re.search(r"\.line\{[^}]*white-space:pre-wrap", worker)
    check(bool(line_css), "worker.js 읽기 화면 .line")
    page = read(PAGE)
    bubble_css = re.search(r"\.bubble\{[^}]*\}", page, re.S)
    check(bool(bubble_css) and "white-space:pre-wrap" in bubble_css.group(0), "public/index.html .bubble — pre-wrap")
    check("word-break:break-word" in (bubble_css.group(0) if bubble_css else ""),
          "public/index.html .bubble — 긴 낱말 줄바꿈")
    if os.path.exists(MINI):
        mini = read(MINI)
        mini_css = re.search(r"\.bubble\s*\{[^}]*white-space:\s*pre-wrap", mini, re.S)
        check(bool(mini_css), "mini-apps/office-hub .bubble")
        check(mini.count("bubble.textContent = m.text") >= 1,
              "미니앱은 textContent 로 그린다(pre-wrap 이 살아 있다)")
    else:
        SKIPS.append("mini-apps/office-hub/index.html 없음 — 미니앱 CSS 검사 건너뜀")
        print("  skip ", SKIPS[-1])

    print("[5] 배포 확인용 BUILD 는 이번 빌드")
    check('const BUILD = "2026-12-12-para-format"' in worker, "BUILD 2026-12-12-para-format")

    print()
    for s in SKIPS:
        print("SKIP:", s)
    if FAILS:
        print("RESULT: FAIL (%d)" % len(FAILS))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
