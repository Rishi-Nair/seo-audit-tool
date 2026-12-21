"""
Serve the demo site locally, with the redirects a real site would have.

    python demo-site/serve.py        # http://localhost:8001

The demo site belongs to a made-up coffee shop and has deliberate SEO problems
so the audit has something to find.
"""

from __future__ import annotations

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REDIRECTS = {
    "/press": "/news",        # a redirect chain: /press -> /news -> /about
    "/news": "/about",
}


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # keep test output quiet
        pass

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/") or "/"
        if path in REDIRECTS:
            self.send_response(301)
            self.send_header("Location", REDIRECTS[path])
            self.end_headers()
            return
        if path != "/" and "." not in path.rsplit("/", 1)[-1]:
            candidate = ROOT / (path.lstrip("/") + ".html")
            if candidate.exists():
                self.path = path + ".html"
        return super().do_GET()


def make_server(port: int = 8001) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(ROOT)))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
    print(f"Demo site on http://localhost:{port}")
    make_server(port).serve_forever()
