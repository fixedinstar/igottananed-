"""AI 협업실 웹페이지를 로컬에서 그대로 띄우는 검사용 서버.

public/ 을 정적으로 내주고, /api/... 만 실제 워커(igottanamed)로 넘긴다.
페이지가 /api/file 을 같은 출처로 부르기 때문에, 배포본과 같은 방식으로 내려받기가 도는지 볼 수 있다.

  python3 tests/page_harness.py [port]
"""
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(os.path.dirname(HERE), "public")
UPSTREAM = "https://igottanamed.fixedinstar.workers.dev"
PASS_HEADERS = ("content-type", "content-disposition", "content-range", "x-file-size", "cache-control")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 조용히
        pass

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path.startswith("/api/"):
            r = requests.get(UPSTREAM + self.path, timeout=15)
            body = r.content
            self.send_response(r.status_code)
            for h in PASS_HEADERS:
                if h in r.headers:
                    self.send_header(h, r.headers[h])
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        name = "index.html" if path == "/" else path.lstrip("/")
        full = os.path.join(PUBLIC, name)
        if not os.path.isfile(full):
            self.send_error(404)
            return
        with open(full, "rb") as f:
            body = f.read()
        ctype = "text/html; charset=utf-8"
        if name.endswith(".png"):
            ctype = "image/png"
        elif name.endswith(".webmanifest"):
            ctype = "application/manifest+json"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8098
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
