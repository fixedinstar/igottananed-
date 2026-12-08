"""AI 협업실 · 메시지 삭제 검사.

연주 님 요청(2026-12-07, 방 #164): "삭제버튼도 넣어주고."
worker.js 의 삭제 규칙(applyDelete·deletedSince)을 소스에서 그대로 잘라 quickjs 로 돌리고,
API·화면·미니앱 배선까지 소스로 확인한다.

사용법:
  python3 tests/test_delete.py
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
MINI = os.path.join(ROOT, "..", "..", "mini-apps", "ai-collab-room", "index.html")
MINI_APP = os.path.join(ROOT, "..", "..", "mini-apps", "ai-collab-room", "app.py")

START = "/* ------------------------------------------------ 메시지 삭제 */"
END = "/* ------------------------------------------------ API */"

FAILS = []


def check(cond, label, detail=""):
    if cond:
        print("  ok  ", label)
    else:
        print("  FAIL", label, detail)
        FAILS.append(label)


def load_section():
    with open(WORKER, encoding="utf-8") as f:
        src = f.read()
    section = src[src.index(START):src.index(END, src.index(START))]
    if "function applyDelete(" not in section or "function deletedSince(" not in section:
        raise SystemExit("worker.js 에서 applyDelete/deletedSince 를 찾지 못했어요.")
    consts = []
    for name in ("const MAX_DELETED = ", "const ROOM_OWNER = "):
        i = src.index(name)
        consts.append(src[i:src.index(";", i) + 1])
    return src, "\n".join(consts) + "\n" + section


def make_room():
    return {
        "seq": 4,
        "msgs": [
            {"id": 1, "who": "연주", "text": "내 글", "ts": "2026-12-07T00:00:00.000Z"},
            {"id": 2, "who": "피클", "text": "비서의 말", "ts": "2026-12-07T00:01:00.000Z"},
            {
                "id": 3, "who": "연주", "text": "사진", "ts": "2026-12-07T00:02:00.000Z",
                "attachments": [{"id": "abc12345", "name": "a.png", "type": "image/png",
                                 "size": 10, "url": "/api/file?k=main&id=abc12345"}],
            },
            {"id": 4, "who": "제미나이", "text": "AI 답", "ts": "2026-12-07T00:03:00.000Z"},
        ],
    }


def main():
    src, section = load_section()
    ctx = quickjs.Context()
    ctx.eval("function nowIso(){ return '2026-12-07T09:00:00.000Z'; }")
    ctx.eval(section)
    ctx.eval(
        """
        function __del(room, id, who, at) { return JSON.stringify(applyDelete(room, id, who, at)); }
        function __dels(room, dsince) { return JSON.stringify(deletedSince(room, dsince)); }
        function __room() { return JSON.stringify(ROOM); }
        """
    )

    def room():
        ctx.eval("var ROOM = %s;" % json.dumps(make_room()))

    def delete(mid, who, at=None):
        return json.loads(ctx.eval("__del(ROOM, %d, %s, %s)" % (
            mid, json.dumps(who), json.dumps(at))))

    print("[1] 내 글 지우기")
    room()
    res = delete(1, "연주")
    check(res["ok"] and res["id"] == 1, "삭제 성공", res)
    check(res["drev"] == 1, "삭제 번호 1", res)
    state = json.loads(ctx.eval("__room()"))
    check([m["id"] for m in state["msgs"]] == [2, 3, 4], "목록에서 빠졌다", [m["id"] for m in state["msgs"]])
    check(state["deleted"] == [{"id": 1, "drev": 1, "at": "2026-12-07T09:00:00.000Z"}],
          "지운 글 흔적(id·drev·at)이 남는다", state.get("deleted"))

    print("[2] 남의 글은 못 지운다")
    res = delete(2, "제미나이")
    check(not res["ok"] and res["code"] == 403, "403 으로 거절", res)
    check(json.loads(ctx.eval("__room()"))["msgs"][0]["id"] == 2, "피클 글 그대로")

    print("[3] 방 주인(연주)은 남의 글도 지운다")
    res = delete(4, "연주")
    check(res["ok"] and res["drev"] == 2, "연주가 AI 글을 지운다", res)
    state = json.loads(ctx.eval("__room()"))
    check(4 not in [m["id"] for m in state["msgs"]], "AI 글도 목록에서 빠진다")
    check(len(state["deleted"]) == 2, "흔적 두 개", state["deleted"])

    print("[4] 없는 id")
    res = delete(999, "연주")
    check(not res["ok"] and res["code"] == 404, "404 로 거절", res)

    print("[5] 첨부가 있는 글도 지울 수 있다")
    room()
    res = delete(3, "연주")
    check(res["ok"], "지운다", res)
    check("attachments" in res["msg"], "지운 글의 첨부 정보를 돌려준다(파일 정리용)")

    print("[6] deletedSince — 폴링은 지난 번 뒤에 지워진 글만")
    room()
    delete(1, "연주")
    delete(2, "피클" if False else "연주")
    d0 = json.loads(ctx.eval("__dels(ROOM, 0)"))
    check([x["id"] for x in d0] == [1, 2], "dsince=0 이면 지워진 글 전부", d0)
    d1 = json.loads(ctx.eval("__dels(ROOM, 1)"))
    check([x["id"] for x in d1] == [2], "dsince=1 이면 그 뒤만", d1)
    d9 = json.loads(ctx.eval("__dels(ROOM, 9)"))
    check(d9 == [], "다 받은 뒤에는 빈 목록", d9)
    check(all(set(x) == {"id", "drev"} for x in d0), "폴링 응답은 id·삭제 번호만", d0)

    print("[7] 흔적은 MAX_DELETED 개까지만 남긴다")
    room()
    ctx.eval(
        """
        var ROOM2 = {seq: 300, msgs: [], deleted: [], drev: 0};
        for (var i = 1; i <= 220; i++) { ROOM2.seq = i; ROOM2.msgs.push({id: i, who: "연주", text: "m" + i, ts: "2026-12-07T00:00:00.000Z"}); }
        for (var j = 1; j <= 220; j++) { applyDelete(ROOM2, j, "연주", "2026-12-07T09:00:00.000Z"); }
        """
    )
    n = int(ctx.eval("ROOM2.deleted.length"))
    check(n == 200, "200개까지만 남는다", n)
    check(int(ctx.eval("ROOM2.drev")) == 220, "삭제 번호는 계속 오른다", ctx.eval("ROOM2.drev"))
    check(int(ctx.eval("ROOM2.deleted[ROOM2.deleted.length-1].id")) == 220, "가장 최근 것이 마지막", None)

    print("[8] 흔적 목록이 없던 방도 견딘다")
    ctx.eval('var ROOM3 = {seq: 1, msgs: [{id: 1, who: "연주", text: "x", ts: "2026-12-07T00:00:00.000Z"}]};')
    check(ctx.eval('JSON.stringify(deletedSince(ROOM3, 0))') == "[]", "deleted 없음 → 빈 목록")
    check(json.loads(ctx.eval('JSON.stringify(applyDelete(ROOM3, 1, "연주", "at"))'))["ok"], "삭제는 된다")

    print("[9] API·화면 배선")
    check('path === "/api/delete"' in src, "/api/delete 라우트")
    api = src[src.index("async function apiDelete("):]
    api = api[:api.index("\n}\n")]
    check("generateReplies" not in api and "askProvider" not in api, "삭제는 AI를 부르지 않는다")
    check("writeRoom(env, k, room)" in api, "삭제를 KV 에 저장한다")
    check("ROOM_KV.delete(fileKey(k, fid))" in api, "첨부 파일도 정리한다")
    check("deleted: deletedSince(room, dsince)" in src, "/api/msgs 가 deleted 를 함께 준다")
    check("drev: drev" in src, "/api/msgs 가 drev 를 준다")
    check("delete: true" in src, "/health 에 delete 표시")

    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    check("/api/delete" in page, "페이지가 /api/delete 로 지운다")
    check("function askDelete(" in page and "function deleteMessage(" in page, "삭제 확인·지우기 함수")
    check("function removeMessage(" in page, "화면에서 걷어 내는 함수")
    check("&dsince=" in page, "폴링이 dsince 를 보낸다")
    check("d.deleted" in page, "폴링이 지워진 글을 반영한다")
    check('className = "act-btn del-btn"' in page, "삭제 버튼")
    check(".msg:not(.deletable) .del-btn{display:none}" in page, "지울 수 있는 글에만 삭제 버튼")
    act = page[page.index(".meta .act-btn{"):]
    act = act[:act.index("}")]
    check("border:1px solid var(--line)" in act and "border-radius:999px" in act and "opacity" not in act,
          "수정 버튼이 테두리 있는 알약형이고 늘 보인다(투명도로 숨기지 않음)")
    check(".meta .del-btn{color:#d05555; border-color:rgba(208,85,85,.38)}" in page,
          "삭제 버튼은 붉은 테두리")
    check("del-confirm" in page and "이 메시지를 지울까요?" in page, "지우기 전 한 번 묻는다")

    print("[10] 페이지 스크립트 문법")
    script = page[page.index("<script>"):]
    script = script[:script.index("</script>")].replace("<script>", "", 1)
    ok = True
    try:
        quickjs.Context().eval("(function(){%s})" % script.replace("</", "<\\/"))
    except Exception as exc:  # noqa: BLE001
        ok = False
        print("   ", exc)
    check(ok, "public/index.html 스크립트가 파싱된다")

    print("[11] 미니앱")
    with open(MINI, encoding="utf-8") as f:
        mini = f.read()
    check("api/delete" in mini and "&dsince=" in mini, "미니앱도 같은 삭제 API·폴링")
    check("function askDelete(" in mini and "function deleteMessage(" in mini, "미니앱 삭제 확인·지우기")
    # 주석을 걷어 낸 코드에서만 본다(설명 문장에 confirm() 이 나오는 것은 괜찮다).
    code = re.sub(r"/\*[\s\S]*?\*/", "", mini)
    code_lines = [ln for ln in code.splitlines() if not ln.strip().startswith("//")]
    check(not any("confirm(" in ln for ln in code_lines), "미니앱은 confirm() 을 쓰지 않는다(항상 '아니오')")
    script = mini[mini.index("<script>"):]
    script = script[:script.index("</script>")].replace("<script>", "", 1)
    ok = True
    try:
        quickjs.Context().eval("(function(){%s})" % script.replace("</", "<\\/"))
    except Exception as exc:  # noqa: BLE001
        ok = False
        print("   ", exc)
    check(ok, "미니앱 스크립트가 파싱된다")

    with open(MINI_APP, encoding="utf-8") as f:
        app_src = f.read()
    check('@app.post("/api/delete")' in app_src, "미니앱 백엔드에 /api/delete 중계")
    check('BASE + "/api/delete"' in app_src, "워커의 /api/delete 로 넘긴다")
    check('"dsince": dsince' in app_src, "미니앱 백엔드가 dsince 를 넘긴다")
    check('"drev": int((msgs_doc or {}).get("drev") or 0)' in app_src, "초기 데이터에 drev")

    print()
    if FAILS:
        print("RESULT: FAIL (%d)" % len(FAILS))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
