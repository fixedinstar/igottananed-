"""AI 협업실 · 메시지 수정 검사.

연주 님 요청 "@피클 메세지 수정 되게끔 고쳐놔" (2026-12-07).
worker.js 의 수정 로직(applyEdit·editsSince)을 소스에서 그대로 잘라 quickjs 로 돌리고,
API·화면 코드가 그 규칙대로 이어져 있는지도 소스로 확인한다. 실제 배포될 코드를 대상으로 한다.

사용법:
  python3 tests/test_edit.py
  (quickjs 필요: pip install quickjs)
"""
import json
import os
import re
import sys

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORKER = os.path.join(ROOT, "src", "worker.js")
PAGE = os.path.join(ROOT, "public", "index.html")

START = "/* ------------------------------------------------ 메시지 수정 */"
END = "/* ------------------------------------------------ API */"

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
    if "function applyEdit(" not in section or "function editsSince(" not in section:
        raise SystemExit("worker.js 에서 applyEdit/editsSince 를 찾지 못했어요.")
    k = src.index("const MAX_TEXT = ")
    max_text = src[k:src.index(";", k) + 1]
    return src, max_text + "\n" + section


def make_room():
    return {
        "seq": 3,
        "msgs": [
            {"id": 1, "who": "연주", "text": "원본", "ts": "2026-12-07T00:00:00.000Z"},
            {"id": 2, "who": "피클", "text": "비서의 말", "ts": "2026-12-07T00:01:00.000Z"},
            {
                "id": 3, "who": "연주", "text": "", "ts": "2026-12-07T00:02:00.000Z",
                "attachments": [{"id": "abc12345", "name": "a.png", "type": "image/png", "size": 10,
                                 "url": "/api/file?k=main&id=abc12345"}],
            },
        ],
    }


def main():
    src, section = load_worker()
    ctx = quickjs.Context()
    ctx.eval("function nowIso(){ return '2026-12-07T09:00:00.000Z'; }")
    ctx.eval(section)
    ctx.eval(
        """
        function __edit(room, id, who, text, at) { return JSON.stringify(applyEdit(room, id, who, text, at)); }
        function __edits(room, esince) { return JSON.stringify(editsSince(room, esince)); }
        function __room() { return JSON.stringify(ROOM); }
        """
    )

    def room():
        ctx.eval("var ROOM = %s;" % json.dumps(make_room()))
        return json.loads(ctx.eval("__room()"))

    def edit(rid, who, text, at=None):
        return json.loads(ctx.eval("__edit(ROOM, %d, %s, %s, %s)" % (
            rid, json.dumps(who), json.dumps(text), json.dumps(at))))

    print("[1] 내 글 고치기")
    r = room()
    res = edit(1, "연주", "  고친 글  ", "2026-12-07T09:00:00.000Z")
    check(res["ok"] and res["changed"], "수정 성공", res)
    m = json.loads(ctx.eval("JSON.stringify(ROOM.msgs[0])"))
    check(m["text"] == "고친 글", "앞뒤 공백을 빼고 저장", m["text"])
    check(m.get("edited_at") == "2026-12-07T09:00:00.000Z", "edited_at 기록", m.get("edited_at"))
    check(m.get("edited_rev") == 1, "edited_rev=1", m.get("edited_rev"))
    check(int(ctx.eval("Number(ROOM.erev) || 0")) == 1, "방 erev=1")

    print("[2] 남의 글은 못 고친다")
    res = edit(2, "연주", "몰래 바꾸기")
    check(not res["ok"] and res["code"] == 403, "403 으로 거절", res)
    check(json.loads(ctx.eval("JSON.stringify(ROOM.msgs[1])"))["text"] == "비서의 말", "피클 글 그대로")

    print("[3] 없는 id")
    res = edit(999, "연주", "없는 글")
    check(not res["ok"] and res["code"] == 404, "404 로 거절", res)

    print("[4] 빈 내용")
    res = edit(1, "연주", "   ")
    check(not res["ok"] and res["code"] == 400, "글이고 첨부도 없으면 400", res)
    res = edit(3, "연주", "")
    check(res["ok"], "첨부만 있는 글은 빈 글로 고쳐도 됨(첨부 유지)", res)

    print("[5] 같은 내용이면 아무것도 안 바꾼다")
    r2 = room()
    res = edit(1, "연주", "원본")
    check(res["ok"] and res["changed"] is False, "changed=false", res)
    check(int(ctx.eval("Number(ROOM.erev) || 0")) == 0, "erev 그대로 0")
    check(json.loads(ctx.eval("JSON.stringify(ROOM.msgs[0])")).get("edited_at") is None, "edited_at 없음")

    print("[6] 긴 글은 MAX_TEXT 로 자른다")
    r3 = room()
    longtext = "가" * 9000
    res = edit(1, "연주", longtext)
    saved = json.loads(ctx.eval("JSON.stringify(ROOM.msgs[0])"))["text"]
    check(res["ok"] and len(saved) == 8000, "8000자로 제한", len(saved))

    print("[7] editsSince — 폴링은 고쳐진 글만 가져간다")
    r4 = room()
    edit(1, "연주", "첫 수정")
    edit(1, "연주", "두 번째 수정")
    edit(3, "연주", "사진 글 수정")
    e0 = json.loads(ctx.eval("__edits(ROOM, 0)"))
    check(len(e0) == 2, "esince=0 이면 고쳐진 글 2개", [x["id"] for x in e0])
    e2 = json.loads(ctx.eval("__edits(ROOM, 2)"))
    check([x["id"] for x in e2] == [3], "esince=2 면 그 뒤(3번)만", e2)
    e9 = json.loads(ctx.eval("__edits(ROOM, 9)"))
    check(e9 == [], "다 받은 뒤에는 빈 목록", e9)
    check(all("ts" not in x and "who" not in x for x in e0), "폴링 응답은 id·text·시각·번호만")

    print("[8] API·화면 배선")
    check('path === "/api/edit"' in src, "/api/edit 라우트")
    api = src[src.index("async function apiEdit("):]
    api = api[:api.index("\n}\n", api.index("return json({ ok: true, msg: res.msg"))]
    check("generateReplies" not in api and "askProvider" not in api, "수정은 AI를 부르지 않는다")
    check("edits: editsSince(room, esince)" in src, "/api/msgs 가 edits 를 함께 준다")
    build = re.search(r'const BUILD = "([^"]+)"', src)
    check(bool(build) and build.group(1).startswith("2026-12-12"),
          "BUILD 는 이번 배포 표시", build.group(1) if build else "없음")

    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    check("/api/edit" in page, "페이지가 /api/edit 로 저장")
    check("&esince=" in page, "폴링이 esince 를 보낸다")
    check("(수정됨)" in page, "(수정됨) 표시")
    check("function startEdit(" in page and "function applyEdited(" in page, "편집기·반영 함수")

    print("[9] 페이지 스크립트 문법")
    script = page[page.index("<script>"):]
    script = script[:script.index("</script>")].replace("<script>", "", 1)
    ok = True
    try:
        quickjs.Context().eval("(function(){%s})" % script.replace("</", "<\\/"))
    except Exception as exc:  # noqa: BLE001
        ok = False
        print("   ", exc)
    check(ok, "public/index.html 스크립트가 파싱된다")

    with open(os.path.join(ROOT, "..", "..", "mini-apps", "ai-collab-room", "index.html"), encoding="utf-8") as f:
        mini = f.read()
    check("api/edit" in mini and "&esince=" in mini, "미니앱도 같은 수정 API·폴링")

    print()
    if FAILS:
        print("RESULT: FAIL (%d)" % len(FAILS))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
