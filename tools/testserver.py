"""A local server with every kind of reply Lancet has to handle.

python3 tools/testserver.py [port]      default 8787
"""
import base64, gzip, hashlib, json, socketserver, struct, sys, time
from http.server import BaseHTTPRequestHandler

TYPES = [
    {"kind": "OBJECT", "name": "Query", "description": "Everything you can ask", "fields": [
        {"name": "user", "description": "One user by id", "isDeprecated": False,
         "args": [{"name": "id", "type": {"kind": "NON_NULL", "ofType": {"kind": "SCALAR", "name": "ID"}}}],
         "type": {"kind": "OBJECT", "name": "User"}},
        {"name": "users", "description": "All users", "isDeprecated": False, "args": [],
         "type": {"kind": "LIST", "ofType": {"kind": "OBJECT", "name": "User"}}}]},
    {"kind": "OBJECT", "name": "User", "description": "A person", "fields": [
        {"name": n, "description": "", "isDeprecated": False, "args": [], "type": {"kind": "SCALAR", "name": t}}
        for n, t in (("id", "ID"), ("name", "String"))]},
    {"kind": "SCALAR", "name": "ID"}, {"kind": "SCALAR", "name": "String"},
]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def reply(self, status, body, kind="application/json", headers=()):
        data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def handle_any(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        path = self.path.split("?")[0]
        if path == "/login":
            self.reply(200, {"token": "tok-%d" % (time.time() * 1000), "user": {"id": 7}}, headers=[("Set-Cookie", "session=abc; Path=/; HttpOnly")])
        elif path == "/me":
            ok = self.headers.get("Authorization", "").startswith("Bearer tok-")
            self.reply(200 if ok else 401, {"ok": ok, "auth": self.headers.get("Authorization")})
        elif path == "/redirect":
            self.reply(302, "", headers=[("Location", "/echo?from=redirect")])
        elif path == "/gzip":
            self.reply(200, gzip.compress(json.dumps({"compressed": True}).encode()), headers=[("Content-Encoding", "gzip")])
        elif path == "/slow":
            time.sleep(5)
            self.reply(200, {"slow": True})
        elif path == "/big":
            row = {"id": 0, "name": "Ada Lovelace", "tags": ["math", "engines"], "score": 12.5, "active": True, "note": None}
            self.reply(200, json.dumps([dict(row, id=i) for i in range(50_000)]))
        elif path == "/html":
            self.reply(200, "<!doctype html><title>Hi</title><p>Hello</p>", "text/html")
        elif path == "/teapot":
            self.reply(418, {"error": "I'm a teapot"})
        elif path == "/graphql":
            query = json.loads(body or b"{}")
            if "__schema" in query.get("query", ""):
                self.reply(200, {"data": {"__schema": {"queryType": {"name": "Query"}, "mutationType": None, "subscriptionType": None, "types": TYPES}}})
            else:
                self.reply(200, {"data": {"user": {"id": (query.get("variables") or {}).get("id"), "name": "Ada"}}})
        elif path == "/sse":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            for i in range(5):
                self.wfile.write(f"id: {i}\nevent: tick\ndata: {{\"n\": {i}}}\n\n".encode())
                self.wfile.flush()
                time.sleep(0.4)
        elif path == "/ws":
            self.websocket()
        else:
            self.reply(200, {"method": self.command, "path": self.path, "headers": self.headers.items(), "body": body.decode("utf-8", "replace")})

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = handle_any

    def websocket(self):
        key = self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", base64.b64encode(hashlib.sha1(key.encode()).digest()).decode())
        self.end_headers()
        self.close_connection = True
        self.frame(1, b"welcome")
        while True:
            head = self.rfile.read(2)
            if len(head) < 2:
                return
            op, size = head[0] & 15, head[1] & 127
            if size == 126:
                size = struct.unpack(">H", self.rfile.read(2))[0]
            elif size == 127:
                size = struct.unpack(">Q", self.rfile.read(8))[0]
            mask = self.rfile.read(4)
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(size)))
            if op == 8:
                self.frame(8, data[:2])
                return
            if op == 9:
                self.frame(10, data)
            elif data == b"bye":
                self.frame(8, struct.pack(">H", 4001) + b"see you")
                return
            else:
                self.frame(op, b"echo: " + data if op == 1 else data)

    def frame(self, op, data):
        size = bytes([len(data)]) if len(data) < 126 else b"\x7e" + struct.pack(">H", len(data))
        self.wfile.write(bytes([128 | op]) + size + data)
        self.wfile.flush()

    def log_message(self, *args):
        pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8787
    with Server(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{port}", flush=True)
        server.serve_forever()
