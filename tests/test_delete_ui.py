"""AI 협업실 · 메시지 수정·삭제 버튼 UI 검사 (실제 브라우저).

연주 님 요청(2026-12-07, 방 #164): "메세지 수정 어떻게 하는 거야. 안되는거 같은데? 삭제버튼도 넣어주고."
  - `수정`·`삭제` 버튼이 마우스를 올리지 않아도 보이는지
  - `삭제` → 한 번 더 묻고(취소/삭제) → 지우면 다른 화면에서도 새로고침 없이 사라지는지
  - 새로고침해도 지운 글이 남아 있지 않은지

사용법:
  # 1) 로컬(worker.js 규칙을 흉내 내는 검사용 서버) — main 방을 건드리지 않는다
  python3 tests/mock_room.py 8097 &
  python3 tests/test_delete_ui.py "http://127.0.0.1:8097/?k=test-del-1207"

  # 2) 배포본 (전용 방만 쓴다 — main 은 절대 건드리지 않는다)
  python3 tests/test_delete_ui.py "https://igottanamed.fixedinstar.workers.dev/?k=test-del-1207"
"""
import sys
import time

import requests
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "https://igottanamed.fixedinstar.workers.dev/?k=test-del-1207"
STAMP = str(int(time.time()))
MINE = "지울 내 글 @피클 " + STAMP
OTHER = "남의 글 " + STAMP

FAILS = []


def check(cond, label, detail=""):
    if cond:
        print("  ok  ", label)
    else:
        print("  FAIL", label, detail)
        FAILS.append(label)


def api_origin(url):
    return url.split("?")[0].rstrip("/")


def api_room(url):
    q = url.split("?")[1] if "?" in url else ""
    for part in q.split("&"):
        if part.startswith("k="):
            return part[2:]
    return "main"


def send_as(url, who, text):
    """다른 사람(피클) 이름으로 글 하나 남긴다 — 방 주인이 남의 글도 지울 수 있는지 보려고."""
    r = requests.post(
        api_origin(url) + "/api/send",
        json={"k": api_room(url), "who": who, "text": text},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()["msg"]


def find_id(page, token):
    return page.evaluate(
        """(t) => {
             const m = [...document.querySelectorAll('.msg')].reverse().find(el => (el.textContent||'').includes(t));
             return m ? m.dataset.id : null;
           }""",
        token,
    )


def visible_opacity(page, selector):
    return page.evaluate(
        """(sel) => {
             const el = document.querySelector(sel);
             if (!el) return -1;
             const r = el.getBoundingClientRect();
             if (!r.width || !r.height) return -1;
             return parseFloat(getComputedStyle(el).opacity);
           }""",
        selector,
    )


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 430, "height": 900})
        a = ctx.new_page()
        b = ctx.new_page()
        a.goto(URL, wait_until="networkidle")
        b.goto(URL, wait_until="networkidle")

        print("[1] 메시지 보내기")
        a.fill("#input", MINE)
        a.press("#input", "Enter")
        a.wait_for_selector(".msg:has-text('%s')" % STAMP, timeout=20000)
        mid = find_id(a, STAMP)
        check(bool(mid), "내 화면에 원본 표시 (id=%s)" % mid)
        b.wait_for_selector('.msg[data-id="%s"]' % mid, timeout=20000)
        check(True, "다른 화면(폴링)에도 도착")

        print("[2] 버튼이 마우스를 올리지 않아도 보인다")
        sel_edit = '.msg[data-id="%s"] .edit-btn' % mid
        sel_del = '.msg[data-id="%s"] .del-btn' % mid
        op_edit = visible_opacity(a, sel_edit)
        op_del = visible_opacity(a, sel_del)
        check(op_edit >= 0.5, "수정 버튼이 보인다(opacity=%s)" % op_edit)
        check(op_del >= 0.5, "삭제 버튼이 보인다(opacity=%s)" % op_del)
        a.screenshot(path="/tmp/ai-collab-buttons.png")

        print("[3] 삭제는 한 번 더 묻고, 취소하면 그대로")
        a.click(sel_del)
        a.wait_for_selector('.msg[data-id="%s"] .del-confirm' % mid, timeout=5000)
        check(True, "삭제 확인 줄이 뜬다")
        a.click('.msg[data-id="%s"] .del-confirm .no' % mid)
        a.wait_for_selector('.msg[data-id="%s"] .del-confirm' % mid, state="detached", timeout=5000)
        check(a.locator('.msg[data-id="%s"]' % mid).count() == 1, "취소하면 글이 남는다")

        print("[4] 삭제하면 두 화면에서 모두 사라진다(폴링)")
        a.click(sel_del)
        a.wait_for_selector('.msg[data-id="%s"] .del-confirm .yes' % mid, timeout=5000)
        a.click('.msg[data-id="%s"] .del-confirm .yes' % mid)
        a.wait_for_selector('.msg[data-id="%s"]' % mid, state="detached", timeout=10000)
        check(True, "내 화면에서 사라진다")
        b.wait_for_selector('.msg[data-id="%s"]' % mid, state="detached", timeout=20000)
        check(True, "다른 화면에서도 새로고침 없이 사라진다(dsince)")

        print("[5] 새로고침해도 지운 글이 없다")
        a.reload(wait_until="networkidle")
        a.wait_for_timeout(1500)
        check(a.locator(".msg:has-text('%s')" % STAMP).count() == 0, "다시 열어도 지운 글이 없다")

        print("[6] 방 주인은 남의 글도 지울 수 있다")
        other = send_as(URL, "피클", OTHER)
        oid = str(other["id"])
        a.wait_for_selector('.msg[data-id="%s"]' % oid, timeout=20000)
        check(a.locator('.msg[data-id="%s"] .edit-btn:visible' % oid).count() == 0,
              "남의 글에는 수정 버튼이 보이지 않는다")
        check(a.locator('.msg[data-id="%s"] .del-btn:visible' % oid).count() == 1,
              "남의 글에도 삭제 버튼은 보인다")
        a.click('.msg[data-id="%s"] .del-btn' % oid)
        a.wait_for_selector('.msg[data-id="%s"] .del-confirm .yes' % oid, timeout=5000)
        a.click('.msg[data-id="%s"] .del-confirm .yes' % oid)
        a.wait_for_selector('.msg[data-id="%s"]' % oid, state="detached", timeout=10000)
        check(True, "남의 글도 지워진다")

        browser.close()

    print()
    if FAILS:
        print("RESULT: FAIL (%d)" % len(FAILS))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
