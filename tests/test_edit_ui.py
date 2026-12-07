"""AI 협업실 · 메시지 수정 UI 검사 (실제 브라우저).

말을 남기고 → `수정` 버튼으로 글자를 고치고 → (수정됨)이 붙고 → 새로고침해도 남아 있고,
같은 방을 보고 있는 다른 화면도 새로고침 없이 3초 폴링으로 고친 글자를 받는지 본다.

사용법:
  # 1) 로컬(worker.js 규칙을 흉내 내는 검사용 서버) — main 방을 건드리지 않는다
  python3 tests/mock_room.py 8097 &
  python3 tests/test_edit_ui.py "http://127.0.0.1:8097/?k=test-edit-1207"

  # 2) 배포본 (전용 방만 쓴다 — main 은 절대 건드리지 않는다)
  python3 tests/test_edit_ui.py "https://igottanamed.fixedinstar.workers.dev/?k=test-edit-1207"
"""
import sys
import time

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "https://igottanamed.fixedinstar.workers.dev/?k=test-edit-1207"
STAMP = str(int(time.time()))

ORIGINAL = "수정 전 원본 @피클 " + STAMP
CHANGED = "수정한 글 @피클 " + STAMP

FAILS = []


def check(cond, label, detail=""):
    if cond:
        print("  ok  ", label)
    else:
        print("  FAIL", label, detail)
        FAILS.append(label)


def find_id(page):
    """방금 보낸 글의 data-id — 편집기에 들어가도 같은 요소를 계속 가리킨다."""
    return page.evaluate(
        """(t) => {
             const m = [...document.querySelectorAll('.msg')].reverse().find(el => (el.textContent||'').includes(t));
             return m ? m.dataset.id : null;
           }""",
        STAMP,
    )


def wait_bubble(page, mid, text, timeout=15000):
    page.wait_for_function(
        """([id, t]) => {
             const m = document.querySelector('.msg[data-id="' + id + '"]');
             const b = m && m.querySelector('.bubble');
             return !!b && !b.classList.contains('editing') && (b.textContent||'') === t;
           }""",
        arg=[mid, text],
        timeout=timeout,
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
        a.fill("#input", ORIGINAL)
        a.click("#sendBtn")
        a.wait_for_selector(".msg:has-text('%s')" % STAMP, timeout=15000)
        mid = find_id(a)
        check(bool(mid), "내 화면에 원본 표시 (id=%s)" % mid)
        b.wait_for_selector('.msg[data-id="%s"]' % mid, timeout=15000)
        check(b.locator('.msg[data-id="%s"] .bubble' % mid).inner_text().strip() == ORIGINAL,
              "다른 화면(폴링)에도 원본 도착")

        print("[2] 수정 버튼")
        msg = a.locator('.msg[data-id="%s"]' % mid)
        edit_btn = msg.locator(".edit-btn")
        check(edit_btn.count() == 1, "내 글에 수정 버튼이 있다")
        check(a.locator(".msg:not(.editable) .edit-btn:visible").count() == 0,
              "내가 쓴 글이 아니면 수정 버튼이 보이지 않는다")

        msg.hover()
        edit_btn.click()
        a.wait_for_selector('.msg[data-id="%s"] .edit-input' % mid, timeout=5000)
        check(a.input_value('.msg[data-id="%s"] .edit-input' % mid) == ORIGINAL, "편집기에 원래 글이 들어 있다")
        check(msg.locator(".bubble.editing").count() == 1, "말풍선이 입력칸으로 바뀐다")

        print("[3] 고치고 저장")
        a.fill('.msg[data-id="%s"] .edit-input' % mid, CHANGED)
        a.click('.msg[data-id="%s"] .eb.save' % mid)
        wait_bubble(a, mid, CHANGED, 8000)
        check(True, "저장 뒤 말풍선 글자가 바뀐다")
        check(msg.locator(".edited").is_visible(), "(수정됨) 표시가 보인다")

        print("[4] 다른 화면도 새로고침 없이 반영")
        wait_bubble(b, mid, CHANGED, 15000)
        check(True, "폴링으로 고친 글자가 따라온다(esince)")
        check(b.locator('.msg[data-id="%s"] .edited' % mid).is_visible(), "다른 화면에도 (수정됨)")

        print("[5] 새로고침해도 유지")
        a.reload(wait_until="networkidle")
        a.wait_for_selector('.msg[data-id="%s"]' % mid, timeout=15000)
        wait_bubble(a, mid, CHANGED, 15000)
        check(True, "고친 글이 남아 있다")
        check(a.locator('.msg[data-id="%s"] .edited' % mid).is_visible(), "새로고침 뒤에도 (수정됨)")
        check(a.locator(".msg:has-text('%s')" % ORIGINAL).count() == 0, "원본 글자는 사라졌다")

        print("[6] 취소하면 그대로")
        msg = a.locator('.msg[data-id="%s"]' % mid)
        msg.hover()
        msg.locator(".edit-btn").click()
        a.wait_for_selector('.msg[data-id="%s"] .edit-input' % mid, timeout=5000)
        a.fill('.msg[data-id="%s"] .edit-input' % mid, "버려질 글")
        a.click('.msg[data-id="%s"] .eb.cancel' % mid)
        a.wait_for_selector('.msg[data-id="%s"] .edit-input' % mid, state="detached", timeout=5000)
        check(msg.locator(".bubble").inner_text().strip() == CHANGED, "취소하면 원래 글로 돌아온다")

        browser.close()

    print()
    if FAILS:
        print("RESULT: FAIL (%d)" % len(FAILS))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
