#!/usr/bin/env python3
"""붙여넣기(Ctrl+V · Cmd+V) 첨부 테스트 — Playwright + chromium.

확인하는 것
  1) 그림(스크린샷)을 붙여넣으면 막아 두고(preventDefault) 이름이 screenshot-YYYYMMDD-HHMMSS.png 인
     대기 칩이 생기며, 전송하면 /api/upload 를 거쳐 방에 사진으로 올라간다
  2) 글만 붙여넣으면 기본 동작을 가로채지 않는다
  3) 글+그림이 함께 오면 그림은 첨부로, 글은 커서 자리에 남는다
  4) 이름이 있는 파일은 이름을 그대로 둔다
  5) 방 키 입력칸 등 다른 입력칸의 붙여넣기는 건드리지 않는다
  6) 미니앱 페이지(mini-apps/ai-collab-room/index.html)도 같은 동작을 한다

준비: python3 -m pip install flask playwright && python3 -m playwright install chromium
실행: cd projects/ai-collab-room && python3 tests/test_paste.py
"""
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TMP = tempfile.mkdtemp(prefix="airoom-paste-test-")

# 실제 방(main)·실제 업로드 폴더를 건드리지 않도록 임시 DB·업로드 폴더를 쓴다.
os.environ["DB_PATH"] = os.path.join(TMP, "test.db")
os.environ["UPLOAD_DIR"] = os.path.join(TMP, "uploads")
os.environ["DEFAULT_ROOM"] = "test-attach-1206"
for _k in ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "COHERE_API_KEY"):
    os.environ.pop(_k, None)

sys.path.insert(0, ROOT)
import server  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ROOM = "test-attach-1206"
FAILS = []


def check(cond, label, detail=""):
    if cond:
        print("  ✓ " + label)
    else:
        print("  ✗ " + label + (" — " + str(detail) if detail else ""))
        FAILS.append(label)


# 페이지 안에서 붙여넣기 이벤트를 만든다. dispatchEvent 는 preventDefault 가 불리면 false 를 돌려준다.
JS_PASTE = r"""
async ({ sel, text, html, images, files }) => {
  const dt = new DataTransfer();
  if (text != null) dt.setData("text/plain", text);
  if (html != null) dt.setData("text/html", html);
  for (const img of (images || [])) {
    const blob = await new Promise((res) => {
      const c = document.createElement("canvas");
      c.width = 240; c.height = 140;
      const g = c.getContext("2d");
      g.fillStyle = "#d9557b"; g.fillRect(0, 0, 240, 140);
      g.fillStyle = "#ffffff"; g.font = "20px sans-serif"; g.fillText("paste test", 18, 78);
      c.toBlob(res, img.type || "image/png");
    });
    dt.items.add(new File([blob], img.name || "image.png", { type: img.type || "image/png" }));
  }
  for (const f of (files || [])) {
    const bin = atob(f.b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    dt.items.add(new File([bytes], f.name, { type: f.type }));
  }
  const el = document.querySelector(sel);
  if (el) el.focus();
  const ev = new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true });
  const ok = el.dispatchEvent(ev);
  return { prevented: !ok };
}
"""

JS_CHIPS = r"""
() => Array.from(document.querySelectorAll("#attachRow .attach-chip")).map((c) => {
  const img = c.querySelector("img.thumb");
  return {
    name: (c.querySelector(".an") || {}).textContent || "",
    size: (c.querySelector(".as") || {}).textContent || "",
    thumb: img ? img.src : null,
    thumbW: img ? img.naturalWidth : 0,
  };
})
"""


def main():
    httpd = make_server("127.0.0.1", 0, server.app)
    base = "http://127.0.0.1:%d" % httpd.server_port
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print("테스트 서버:", base, "· 방:", ROOM)

    miniapp_html = open(os.path.join(ROOT, "..", "..", "mini-apps", "ai-collab-room", "index.html"),
                        encoding="utf-8").read()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 900, "height": 900})
        page = ctx.new_page()
        page.on("pageerror", lambda e: FAILS.append("pageerror: %s" % e))
        page.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text
                and print("  [console.error]", m.text))

        # ---------- 1. 그림 붙여넣기 → 대기 칩 ----------
        print("\n[1] 스크린샷 그림 붙여넣기")
        page.goto(base + "/?k=" + ROOM, wait_until="load")
        page.wait_for_selector("#input")
        res = page.evaluate(JS_PASTE, {"sel": "#input", "images": [{"name": "image.png", "type": "image/png"}]})
        chips = page.evaluate(JS_CHIPS)
        check(res["prevented"] is True, "그림 붙여넣기는 기본 동작을 막는다")
        check(len(chips) == 1, "대기 칩 1개", chips)
        if chips:
            import re
            check(re.match(r"^screenshot-\d{8}-\d{6}\.png$", chips[0]["name"]) is not None,
                  "이름이 screenshot-YYYYMMDD-HHMMSS.png", chips[0]["name"])
            check((chips[0]["thumb"] or "").startswith("blob:"), "미리보기 썸네일(blob:)", chips[0]["thumb"])
            page.wait_for_timeout(300)
            check(page.evaluate("() => document.querySelector('#attachRow img.thumb').naturalWidth > 0"),
                  "썸네일 그림이 실제로 그려졌다")
        check(page.eval_on_selector("#input", "el => el.value") == "", "입력창에는 글자가 남지 않는다")
        check(page.eval_on_selector("#sendBtn", "el => !el.disabled"), "첨부만 있어도 전송 버튼이 켜진다")
        page.screenshot(path=os.path.join(HERE, "paste-chip.png"))

        # ---------- 2. 첨부만 전송 → 업로드·말풍선 ----------
        print("\n[2] 첨부만 전송(로컬 서버 · 방 %s)" % ROOM)
        with page.expect_response(lambda r: "/api/upload" in r.url and r.request.method == "POST") as info:
            page.click("#sendBtn")
        up = info.value
        body = up.json()
        check(up.ok and body.get("ok") and body.get("file"), "POST /api/upload 성공", up.status)
        if body.get("file"):
            check(body["file"]["name"].startswith("screenshot-"), "서버가 받은 이름", body["file"]["name"])
            check(body["file"]["type"] == "image/png", "서버가 받은 형식", body["file"]["type"])
        page.wait_for_selector("#log .atts img", timeout=8000)
        src = page.eval_on_selector("#log .atts img", "el => el.src")
        check("/api/file" in src, "말풍선에 사진이 붙었다", src)
        check(len(page.evaluate(JS_CHIPS)) == 0, "보낸 뒤 대기 칩은 비워진다")

        # ---------- 3. 글만 붙여넣기 ----------
        print("\n[3] 글만 붙여넣기")
        page.goto(base + "/?k=" + ROOM + "-text", wait_until="load")
        page.wait_for_selector("#input")
        res = page.evaluate(JS_PASTE, {"sel": "#input", "text": "그냥 글자만"})
        check(res["prevented"] is False, "글만 있을 때는 기본 동작을 막지 않는다")
        check(len(page.evaluate(JS_CHIPS)) == 0, "첨부 칩이 생기지 않는다")

        # ---------- 4. 글 + 그림 ----------
        print("\n[4] 글 + 그림 함께 붙여넣기")
        res = page.evaluate(JS_PASTE, {"sel": "#input", "text": "설명 글",
                                       "images": [{"name": "image.png", "type": "image/png"}]})
        chips = page.evaluate(JS_CHIPS)
        val = page.eval_on_selector("#input", "el => el.value")
        check(res["prevented"] is True, "기본 동작을 막는다")
        check(len(chips) == 1, "그림은 첨부 칩으로", chips)
        check(val == "설명 글", "글은 입력창에 남는다", repr(val))

        # ---------- 5. 이름 있는 파일 ----------
        print("\n[5] 이름이 있는 파일 붙여넣기")
        page.goto(base + "/?k=" + ROOM + "-file", wait_until="load")
        page.wait_for_selector("#input")
        pdf_b64 = "JVBERi0xLjQKJcOkw7zDtsOfCjEgMCBvYmoKPDwvVHlwZS9DYXRhbG9nPj4KZW5kb2JqCg=="
        page.evaluate(JS_PASTE, {"sel": "#input", "files": [{"name": "report.pdf", "type": "application/pdf",
                                                            "b64": pdf_b64}]})
        chips = page.evaluate(JS_CHIPS)
        check(len(chips) == 1 and chips[0]["name"] == "report.pdf", "파일 이름은 그대로 둔다", chips)

        # ---------- 6. 다른 입력칸(방 키) ----------
        print("\n[6] 방 키 입력칸에는 손대지 않는다")
        page.goto(base + "/?k=" + ROOM, wait_until="load")
        page.wait_for_selector("#input")
        res = page.evaluate(JS_PASTE, {"sel": "#keyInput", "images": [{"name": "image.png", "type": "image/png"}]})
        check(res["prevented"] is False, "다른 입력칸의 붙여넣기는 가로채지 않는다")
        check(len(page.evaluate(JS_CHIPS)) == 0, "그때는 첨부 칩도 생기지 않는다")

        # ---------- 6b. 아무 데도 포커스가 없을 때(body) ----------
        print("\n[6b] 입력창 밖(body)에서 붙여넣기")
        res = page.evaluate(JS_PASTE, {"sel": "body", "images": [{"name": "image.png", "type": "image/png"}]})
        chips = page.evaluate(JS_CHIPS)
        check(res["prevented"] is True, "body에서도 그림 붙여넣기를 받는다")
        check(len(chips) == 1, "첨부 칩이 생긴다", chips)
        check(page.evaluate("() => document.activeElement && document.activeElement.id") == "input",
              "입력창으로 포커스가 간다")

        # ---------- 7. 미니앱 페이지 ----------
        print("\n[7] 미니앱 페이지(mini-apps/ai-collab-room/index.html)")
        page2 = ctx.new_page()

        def route(r):
            url = r.request.url
            if "/api/msgs" in url:
                r.fulfill(status=200, content_type="application/json",
                          body='{"ok":true,"msgs":[],"members":["연주","피클"],"configured_ais":[]}')
            elif "api/msgs" in url:
                r.fulfill(status=200, content_type="application/json",
                          body='{"ok":true,"msgs":[],"members":["연주","피클"],"configured_ais":[]}')
            else:
                r.fulfill(status=200, content_type="text/html; charset=utf-8", body=miniapp_html)

        page2.route("**/*", route)
        page2.goto("http://miniapp.test/", wait_until="load")
        page2.wait_for_selector("#input")
        res = page2.evaluate(JS_PASTE, {"sel": "#input", "images": [{"name": "image.png", "type": "image/png"}]})
        chips = page2.evaluate(JS_CHIPS)
        check(res["prevented"] is True, "미니앱도 그림 붙여넣기를 받는다")
        check(len(chips) == 1 and chips[0]["name"].startswith("screenshot-"),
              "미니앱도 screenshot-… 칩을 만든다", chips)
        page2.close()

        browser.close()

    httpd.shutdown()
    print()
    if FAILS:
        print("실패 %d건: %s" % (len(FAILS), FAILS))
        sys.exit(1)
    print("모든 검사 통과")


if __name__ == "__main__":
    main()
