"""模拟模组桥接（标准库实现）：uv run python tests/mock_mod.py [port]

实现与真模组相同的 /state?since 与 /command 接口：
move_to 后逐步向目标靠近，到达后产生 arrived 事件；stop 产生 stopped。
"""
from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs


class MockMod:
    def __init__(self, width=128, height=128, start=(54, 61), delay=0.4):
        self.width = width
        self.height = height
        self.x, self.y = start
        self.target = None
        self.seq = 0
        self.events = []
        self.out_of_map = False
        self.delay = delay
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._move_loop, daemon=True)
        self.thread.start()

    def emit(self, type_, data):
        self.seq += 1
        self.events.append({"seq": self.seq, "type": type_, "ts": int(time.time() * 1000), "data": data})
        self.events = self.events[-256:]

    def _move_loop(self):
        while True:
            time.sleep(self.delay)
            with self.lock:
                if self.target is None:
                    continue
                if (self.x, self.y) == self.target:
                    self.target = None
                    self.emit("arrived", {"x": self.x, "y": self.y})
                    continue
                if self.x != self.target[0]:
                    self.x += 1 if self.target[0] > self.x else -1
                elif self.y != self.target[1]:
                    self.y += 1 if self.target[1] > self.y else -1
                if (self.x, self.y) == self.target:
                    self.target = None
                    self.emit("arrived", {"x": self.x, "y": self.y})

    def state(self, since):
        with self.lock:
            in_map = not self.out_of_map
            return {
                "ok": True,
                "seq": self.seq,
                "state": {
                    "inWorld": True,
                    "inMap": in_map,
                    "scene": "SceneMap" if in_map else "unknown",
                    "map": {"width": self.width, "height": self.height, "areaId": 103} if in_map else None,
                    "player": {"x": self.x, "y": self.y, "hp": 320, "hpMax": 400, "exp": 1200,
                               "immortalPoint": 3, "abilityPoint": 1, "dead": False},
                    "movement": {"active": self.target is not None,
                                 "targetX": self.target[0] if self.target else 0,
                                 "targetY": self.target[1] if self.target else 0,
                                 "status": "moving" if self.target else "idle", "error": ""},
                    "uiBlocking": False,
                    "battleActive": False,
                    "dialogueActive": None,
                },
                "events": [e for e in self.events if e["seq"] > since],
            }

    def command(self, payload):
        cid = payload.get("id")
        type_ = payload.get("type")
        args = payload.get("args") or {}
        with self.lock:
            if not cid or not type_:
                return 200, {"ok": False, "id": cid, "status": "rejected", "error": "bad_request", "message": "缺少 id/type"}
            if self.out_of_map:
                return 200, {"ok": False, "id": cid, "status": "rejected", "error": "not_in_map", "message": "不在地图"}
            if type_ == "stop":
                was = self.target is not None
                self.target = None
                if was:
                    self.emit("stopped", {})
                return 200, {"ok": True, "id": cid, "status": "accepted", "message": ""}
            if type_ == "move_to":
                x, y = args.get("x"), args.get("y")
                if not isinstance(x, int) or not isinstance(y, int):
                    return 200, {"ok": False, "id": cid, "status": "rejected", "error": "bad_request", "message": "需要整数 x/y"}
                if not (0 <= x < self.width and 0 <= y < self.height):
                    return 200, {"ok": False, "id": cid, "status": "rejected", "error": "out_of_range", "message": "坐标越界"}
                self.target = (x, y)
                return 200, {"ok": True, "id": cid, "status": "accepted", "message": ""}
            return 200, {"ok": False, "id": cid, "status": "rejected", "error": "unsupported_command", "message": type_}


MOD = MockMod()


def make_handler():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # 静默
            pass

        def _json(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path == "/health":
                self._json(200, {"ok": True, "seq": MOD.seq})
            elif parsed.path == "/state":
                qs = parse_qs(parsed.query)
                since = int((qs.get("since") or ["0"])[0])
                self._json(200, MOD.state(since))
            else:
                self._json(404, {"ok": False, "error": "not_found"})

        def do_POST(self):
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            try:
                payload = json.loads(raw.decode("utf-8")) if raw else {}
            except Exception:
                self._json(400, {"ok": False, "error": "bad_json"})
                return
            if parsed.path == "/command":
                code, obj = MOD.command(payload)
                self._json(code, obj)
            else:
                self._json(404, {"ok": False, "error": "not_found"})

    return Handler


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18765
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler())
    print(f"mock mod listening on http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
