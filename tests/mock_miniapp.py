"""피클 미니앱 'AI 협업실' 페이지를 로컬 브라우저에서 검사하기 위한 서버.

미니앱 페이지(mini-apps/ai-collab-room/index.html)를 그대로 내주고,
페이지가 부르는 api/... 를 미니앱 백엔드(app.py, 여기서는 8096 포트)로 넘긴다.
(피클 앱 안에서는 앱이 initialData·백엔드를 붙여 주므로, 그 부분만 흉내 내는 것.)

  python3 app.py 로 백엔드를 띄운 뒤
  python3 tests/test_edit_mini.py http://127.0.0.1:8095/?k=test-edit-1207

백엔드는 AI 협업실의 실제 워커로 중계하므로, 전용 테스트 방만 쓴다(main 금지).
"""
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "mini-apps", "ai-collab-room", "index.html")
BACKEND = os.environ.get("MINI_BACKEND", "http://127.0.0.1:8096")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _proxy(self, method):
        target = BACKEND + self.path
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else None
        r = requests.request(
            method, target, data=body,
            headers={"Content-Type": self.headers.get("Content-Type") or "application/json"},
            timeout=20,
        )
        out = r.content
        self.send_response(r.status_code)
        self.send_header("Content-Type", r.headers.get("content-type") or "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self):  # noqa: N802
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            return self._proxy("GET")
        if path not in ("/", "/index.html"):
            self.send_error(404)
            return
        with open(PAGE, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802
        return self._proxy("POST")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8095
    print("mini-app harness on http://127.0.0.1:%d → %s" % (port, BACKEND), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
