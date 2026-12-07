"""AI 협업실 · 메시지 수정 화면 검사용 로컬 서버.

public/ 을 그대로 내주고, /api/... 를 worker.js 와 같은 규칙으로 메모리에 흉내 낸다.
(실제 AI 호출은 하지 않는다 — 화면·폴링·수정만 보는 검사용.)

  python3 tests/mock_room.py [port]

worker.js 의 규칙과 맞춘 부분:
  - GET  /api/msgs?k=&since=&esince=&dsince= → {msgs, edits, erev, deleted, drev, members}
  - POST /api/edit {k,id,who,text}   → 내가 쓴 글만(403), 빈 글은 400, 없으면 404, edited_at/edited_rev
  - POST /api/delete {k,id,who}      → 내 글(또는 방 주인 연주)만, 없으면 404, drev + deleted
  - POST /api/send {k,who,text}      → AI 답장 없음
"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = os.path.join(os.path.dirname(HERE), "public")
MAX_TEXT = 8000

ROOMS = {}
LOCK = threading.Lock()


def room(k):
    return ROOMS.setdefault(k, {"seq": 0, "msgs": [], "erev": 0, "drev": 0, "deleted": []})


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode() or "{}")
        except ValueError:
            return {}

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        q = parse_qs(u.query)
        k = (q.get("k") or ["main"])[0]
        if u.path == "/api/status":
            return self._json({"ok": True, "room": k, "configured_ais": [], "ais": []})
        if u.path == "/api/msgs":
            try:
                since = int((q.get("since") or ["0"])[0])
                esince = int((q.get("esince") or ["0"])[0])
                dsince = int((q.get("dsince") or ["0"])[0])
            except ValueError:
                since = esince = dsince = 0
            with LOCK:
                r = room(k)
                msgs = [m for m in r["msgs"] if m["id"] > since]
                edits = [
                    {"id": m["id"], "text": m["text"], "edited_at": m["edited_at"], "edited_rev": m["edited_rev"]}
                    for m in r["msgs"] if (m.get("edited_rev") or 0) > esince
                ]
                deleted = [{"id": x["id"], "drev": x["drev"]} for x in r["deleted"] if x["drev"] > dsince]
                members = ["연주", "피클"] + sorted({m["who"] for m in r["msgs"]} - {"연주", "피클"})
                return self._json({"ok": True, "room": k, "members": members, "msgs": msgs,
                                   "edits": edits, "erev": r["erev"],
                                   "deleted": deleted, "drev": r["drev"]})
        if u.path.startswith("/api/"):
            return self._json({"ok": False, "error": "not found"}, 404)

        name = "index.html" if u.path == "/" else u.path.lstrip("/")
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

    def do_POST(self):  # noqa: N802
        u = urlparse(self.path)
        data = self._body()
        k = str(data.get("k") or "main")
        if u.path == "/api/send":
            who = str(data.get("who") or "연주")[:32]
            text = str(data.get("text") or "").strip()[:MAX_TEXT]
            with LOCK:
                r = room(k)
                r["seq"] += 1
                msg = {"id": r["seq"], "who": who, "text": text, "ts": "2026-12-07T09:00:00.000Z"}
                r["msgs"].append(msg)
            return self._json({"ok": True, "msg": msg, "replies": [], "pending": []})
        if u.path == "/api/edit":
            try:
                mid = int(data.get("id"))
            except (TypeError, ValueError):
                return self._json({"ok": False, "error": "id is required"}, 400)
            who = str(data.get("who") or "")
            text = str(data.get("text") or "").strip()[:MAX_TEXT]
            with LOCK:
                r = room(k)
                msg = next((m for m in r["msgs"] if m["id"] == mid), None)
                if not msg:
                    return self._json({"ok": False, "error": "그 메시지를 찾지 못했어요"}, 404)
                if msg["who"] != who:
                    return self._json({"ok": False, "error": "내가 쓴 글만 고칠 수 있어요"}, 403)
                if not text and not msg.get("attachments"):
                    return self._json({"ok": False, "error": "내용을 비울 수는 없어요"}, 400)
                if text == msg["text"]:
                    return self._json({"ok": True, "msg": msg, "changed": False, "erev": r["erev"]})
                r["erev"] += 1
                msg["text"] = text
                msg["edited_at"] = "2026-12-07T09:05:00.000Z"
                msg["edited_rev"] = r["erev"]
                return self._json({"ok": True, "msg": msg, "changed": True, "erev": r["erev"]})
        if u.path == "/api/delete":
            try:
                mid = int(data.get("id"))
            except (TypeError, ValueError):
                return self._json({"ok": False, "error": "id is required"}, 400)
            who = str(data.get("who") or "")
            with LOCK:
                r = room(k)
                idx = next((i for i, m in enumerate(r["msgs"]) if m["id"] == mid), None)
                if idx is None:
                    return self._json({"ok": False, "error": "그 메시지를 찾지 못했어요"}, 404)
                msg = r["msgs"][idx]
                if msg["who"] != who and who != "연주":
                    return self._json({"ok": False, "error": "내가 쓴 글만 지울 수 있어요"}, 403)
                r["msgs"].pop(idx)
                r["drev"] += 1
                r["deleted"].append({"id": mid, "drev": r["drev"]})
                return self._json({"ok": True, "id": mid, "drev": r["drev"]})
        return self._json({"ok": False, "error": "not found"}, 404)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8097
    print("mock room on http://127.0.0.1:%d" % port, flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
