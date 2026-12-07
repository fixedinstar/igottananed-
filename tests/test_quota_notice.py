"""AI 협업실 · 한도 초과 때 각 AI가 남기는 마지막 인사를 검사한다.

서버에는 따로 호출 제한을 두지 않고, 각 공급사 무료 한도(HTTP 429 ·
RESOURCE_EXHAUSTED · 뉴런 소진 등)에 걸렸을 때만 그 AI 이름으로
사람 말투의 마지막 인사가 올라가야 한다. 인사에는 '언제 다시 부르면 되는지'
시점(1분 뒤 / 오후 5시 / 내일 오전 9시 / 다음 달 1일)이 반드시 들어간다.

사용법:
  python3 tests/test_quota_notice.py

검사 방식:
  worker.js 안의 '한도 초과 마지막 인사' 구역(QUOTA_* 상수와 quotaNotice 함수)을
  소스에서 그대로 잘라 quickjs 로 실행한다. 정규식과 문구를 파이썬으로 옮겨 적지 않고
  실제 배포될 코드를 돌리는 것이 목적이다.
  (워커 전체는 KV·fetch·AbortSignal 바인딩이 필요해 quickjs 로는 돌리지 않고,
   askProvider 의 catch 가 quotaNotice 를 거치는지는 소스로 확인한다.)

quickjs 가 없으면:  pip install quickjs
"""
import os
import sys

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
WORKER = os.path.join(os.path.dirname(HERE), "src", "worker.js")

START = "/* ------------------------------------------------ 한도 초과 마지막 인사 */"
END = "function askProvider("

# (공급사, 원문 오류, 기대 종류)
CASES = [
    # 제미나이 — 분당 / 일일
    (
        "제미나이",
        "HTTP 429 · Quota exceeded for quota metric 'GenerateContent requests per minute per user' and limit "
        "'GenerateContent requests per minute per user per project' of service 'generativelanguage.googleapis.com'",
        "minute",
    ),
    (
        "제미나이",
        "HTTP 429 · RESOURCE_EXHAUSTED · Quota exceeded for quota metric "
        "'GenerateRequestsPerDayPerProjectPerModel-FreeTier'",
        "day",
    ),
    # 오픈라우터 — 분당 / 하루(free-models-per-day)
    ("오픈라우터", "HTTP 429 · Rate limit exceeded: free-models-per-min", "minute"),
    (
        "오픈라우터",
        "HTTP 429 · Rate limit exceeded: free-models-per-day. Add $10 credits to unlock 1000 free model requests per day",
        "day",
    ),
    ("오픈라우터", "HTTP 402 · Insufficient credits", "day"),
    # 코히어 — Trial 키의 429 (분당 20회·월 1,000회를 함께 안내)
    (
        "코히어",
        "HTTP 429 · You are using a Trial key, which is limited to 1000 API calls per month and 20 API calls per minute.",
        "month",
    ),
    # 클라우드플레어 — 하루 뉴런 소진
    ("클라우드플레어", "AiError: 4006: you have used up your daily free allocation of 10,000 neurons", "day"),
    # 상태 코드만 온 429
    ("제미나이", "HTTP 429", "minute"),
    ("오픈라우터", "HTTP 429", "minute"),
    # 한도가 아닌 오류 — 기존 원인 문구를 그대로 써야 한다
    ("제미나이", "HTTP 401 · API key not valid. Please pass a valid API key.", ""),
    ("오픈라우터", "HTTP 403 · forbidden", ""),
    ("코히어", "HTTP 404 · model not found", ""),
    ("클라우드플레어", "응답 시간 초과", ""),
    ("제미나이", "응답 형식을 읽지 못했어요", ""),
    ("오픈라우터", "HTTP 500 · internal server error", ""),
]

# (공급사, 종류)별로 인사에 반드시 들어 있어야 하는 '언제 다시 부르면 되는지'
EXPECT = {
    ("제미나이", "minute"): ["약 1분", "풀릴 예정이니"],
    ("제미나이", "day"): ["오후 5시", "풀릴 예정이니"],
    ("오픈라우터", "minute"): ["약 1분", "풀릴 예정이니"],
    ("오픈라우터", "day"): ["내일 오전 9시", "풀릴 예정이니"],
    ("클라우드플레어", "minute"): ["약 1분", "풀릴 예정이니"],
    ("클라우드플레어", "day"): ["내일 오전 9시", "풀릴 예정이니"],
    ("코히어", "month"): ["다음 달 1일", "풀릴 예정이니", "약 1분"],
}
TONE = "그때 다시 뵙겠습니다!"

FAILS = []


def load_quota_code():
    with open(WORKER, encoding="utf-8") as f:
        src = f.read()
    i = src.index(START)
    j = src.index(END, i)
    section = src[i:j]
    if "function quotaNotice(" not in section:
        raise SystemExit("worker.js 에서 quotaNotice 함수를 찾지 못했어요.")
    return src, section


def main():
    src, section = load_quota_code()
    ctx = quickjs.Context()
    ctx.eval(section + "\nfunction __q(name, msg) { return quotaNotice(name, new Error(msg)); }")

    for name, msg, kind in CASES:
        got = ctx.eval(f"__q({name!r}, {msg!r})")
        got = "" if got is None else str(got)
        if not kind:
            if got:
                FAILS.append(f"[{name}] 한도가 아닌 오류인데 인사가 나왔어요 · {got}")
            continue
        if not got:
            FAILS.append(f"[{name}] 한도 초과인데 인사가 비었어요 · {msg[:60]}")
            continue
        for word in EXPECT[(name, kind)] + [TONE]:
            if word not in got:
                FAILS.append(f"[{name}/{kind}] '{word}' 안내가 없어요 · {got}")

    # 모든 AI × 모든 종류에 문구가 있고, 지나치게 길지 않은지(1~2문장)
    import json

    names = json.loads(ctx.eval("JSON.stringify(Object.keys(QUOTA_SAY))"))
    kinds = ["minute", "day", "month", "any"]
    for name in names:
        for kind in kinds:
            text = str(ctx.eval(f"QUOTA_SAY[{name!r}][{kind!r}]"))
            if not text or text == "undefined":
                FAILS.append(f"[{name}/{kind}] 문구가 없어요")
                continue
            if len(text) > 130:
                FAILS.append(f"[{name}/{kind}] 너무 길어요({len(text)}자) · {text}")
            if TONE not in text:
                FAILS.append(f"[{name}/{kind}] 말투가 통일되지 않았어요 · {text}")
            if text.count("!") + text.count(".") > 3:
                FAILS.append(f"[{name}/{kind}] 문장이 너무 많아요 · {text}")
            if "퇴근" in text or "불러주세요" in text:
                FAILS.append(f"[{name}/{kind}] 예전 표현이 남았어요 · {text}")

    # askProvider 의 catch 가 한도 인사를 거치고, 아니면 기존 문구로 떨어지는지
    if "quotaNotice(name, err)" not in src:
        FAILS.append("askProvider 의 catch 가 quotaNotice 를 부르지 않아요")
    if '응답을 가져오지 못했어요. (${err && err.message ? err.message : "오류"})' not in src:
        FAILS.append("한도가 아닌 오류의 기존 문구가 사라졌어요")

    print("— 각 AI의 마지막 인사 —")
    for name in names:
        for kind in kinds:
            print(f"  {name}/{kind}: {ctx.eval(f'QUOTA_SAY[{name!r}][{kind!r}]')}")

    if FAILS:
        print("\n실패:")
        for f in FAILS:
            print("  ✗", f)
        return 1
    print(f"\n통과 · 사례 {len(CASES)}개, 문구 {len(names) * len(kinds)}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
