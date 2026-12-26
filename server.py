#!/usr/bin/env python3
"""Local web server for the slideshow. Usage: python3 server.py [port]"""
import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] == "/slides.json":
            self.send_slides()
        else:
            super().do_GET()

    def send_slides(self):
        slides = [
            {"name": f.name, "content": f.read_text("utf-8-sig", errors="replace")}
            for f in (ROOT / "slides").glob("*.md")
        ]
        body = json.dumps(slides).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        # Always revalidate, so edited slides and images show up.
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_request(self, *args):
        pass  # only log errors


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=ROOT))
    print(f"Slideshow running at http://localhost:{port}/  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
