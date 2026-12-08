#!/usr/bin/env python3
"""Serve site/ locally, much as GitHub Pages does. The Content-Security-Policy is in each page's <meta>
tag, so it applies here exactly as it does live.

    python3 scripts/serve.py [port]     # default 8097
"""

import http.server
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site")

HEADERS = {
    "X-Content-Type-Options": "nosniff",
}


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def end_headers(self):
        for k, v in HEADERS.items():
            self.send_header(k, v)
        if self.path.startswith("/api/") or self.path.split("?")[0] in ("/data.json", "/canada.json"):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "public, max-age=60")
        super().end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8097
    print(f"Serving {ROOT} on http://localhost:{port}")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
