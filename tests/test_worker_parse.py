"""AI 협업실 · worker.js 전체가 문법에 맞는지 quickjs 로 파싱한다.

Cloudflare Workers 에 올리기 전에 문법 오류(빠진 괄호·따옴표 등)를 먼저 잡는다.
worker.js 는 ES 모듈이라 `export default {` 만 `const __workerModule = {` 로 바꿔
나머지를 그대로 quickjs 에서 파싱시킨다(바인딩 없이 문법만 본다).

사용법:
  python3 tests/test_worker_parse.py
"""
import os
import sys

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
WORKER = os.path.join(os.path.dirname(HERE), "src", "worker.js")


def main():
    with open(WORKER, encoding="utf-8") as f:
        src = f.read()
    if "export default {" not in src:
        print("FAIL: worker.js 에 export default { 가 없어요")
        return 1
    ctx = quickjs.Context()
    try:
        ctx.eval(src.replace("export default {", "const __workerModule = {", 1))
    except Exception as e:  # noqa: BLE001
        print("FAIL: 파싱 오류 ·", type(e).__name__, str(e)[:400])
        return 1
    if ctx.eval("typeof __workerModule.fetch") != "function":
        print("FAIL: fetch 핸들러를 찾지 못했어요")
        return 1
    print("통과 · worker.js 파싱 OK, fetch 핸들러 있음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
