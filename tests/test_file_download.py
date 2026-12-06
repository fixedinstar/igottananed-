"""AI 협업실 · 첨부 파일 클릭이 실제 '내려받기'가 되는지 확인한다.

사용법:
  python3 tests/test_file_download.py https://igottanamed.fixedinstar.workers.dev/?k=main
  python3 tests/test_file_download.py http://127.0.0.1:8000/?k=main

- .atts a.file (파일 첨부) 를 클릭했을 때 download 이벤트가 뜨고,
  파일 이름이 원래 이름과 같고, 바이트 수가 0보다 큰지 본다.
- 새 탭(target=_blank)이 열리며 끝나면 실패로 본다(아이폰 앱·PWA 에서 막히는 방식).
"""
import sys
import os

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "https://igottanamed.fixedinstar.workers.dev/?k=main"


def main():
    ok = True
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(accept_downloads=True, viewport={"width": 430, "height": 900})
        page = ctx.new_page()
        page.goto(URL, wait_until="networkidle")

        # 파일 첨부 칩이 그려질 때까지 (없으면 최근 글을 더 불러온다)
        page.wait_for_selector(".atts a.file", timeout=15000)
        chips = page.locator(".atts a.file")
        n = chips.count()
        print(f"파일 첨부 칩 {n}개")

        name = chips.nth(n - 1).locator(".nm").inner_text()
        print("클릭할 첨부:", name)

        pages_before = len(ctx.pages)
        try:
            with page.expect_download(timeout=15000) as dl_info:
                chips.nth(n - 1).click()
            dl = dl_info.value
            path = dl.path()
            size = os.path.getsize(path) if path else 0
            print("download:", dl.suggested_filename, size, "bytes")
            if dl.suggested_filename != name:
                print("! 파일 이름이 다르다:", dl.suggested_filename, "!=", name)
                ok = False
            if size <= 0:
                print("! 바이트가 0")
                ok = False
        except Exception as exc:  # noqa: BLE001
            print("! download 이벤트 없음:", exc)
            ok = False

        if len(ctx.pages) > pages_before:
            print("! 새 탭이 열렸다:", [pg.url for pg in ctx.pages[pages_before:]])
            ok = False

        browser.close()
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
