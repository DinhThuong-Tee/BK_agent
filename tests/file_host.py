"""A small file server on this machine that cuts the line, is away for a while, or answers with something else, for the tests
of what the app downloads (the search model, a new version, newer regulations)."""
from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Host(ThreadingHTTPServer):
    """``content``: name → bytes; ``cuts``: bytes after which each next answer breaks off; ``instead``: (status, body) sent in
    place of the next answers; ``away``: hangs up without an answer, as when there is no network; ``asked``: (name, Range)."""
    daemon_threads = True

    def __init__(self, content: dict[str, bytes]):
        super().__init__(("127.0.0.1", 0), Handler)
        self.content, self.cuts, self.instead, self.asked, self.away = dict(content), [], [], [], False
        self.gate = threading.Event()
        self.gate.set()
        threading.Thread(target=self.serve_forever, args=(0.01,), daemon=True).start()

    def url(self, name: str) -> str:
        return f"http://127.0.0.1:{self.server_port}/{name}"

    def close(self) -> None:
        self.gate.set()
        self.shutdown()
        self.server_close()


class Handler(BaseHTTPRequestHandler):
    server: Host

    def log_message(self, *args):
        pass

    def do_GET(self):
        name, start = self.path.rsplit("/", 1)[1], self.headers.get("Range")
        self.server.asked.append((name, start))
        self.server.gate.wait(10)
        if self.server.away:
            return
        if self.server.instead or name not in self.server.content:
            status, body = self.server.instead.pop(0) if self.server.instead else (404, b"")
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        whole = self.server.content[name]
        at = int(start.removeprefix("bytes=").rstrip("-")) if start else 0
        self.send_response(206 if start else 200)
        if start:
            self.send_header("Content-Range", f"bytes {at}-{len(whole) - 1}/{len(whole)}")
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(whole) - at))
        self.end_headers()
        self.wfile.write(whole[at:at + self.server.cuts.pop(0)] if self.server.cuts else whole[at:])
