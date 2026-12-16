"""Local stand-in for PostHog's capture endpoint, used only for testing.

Serves the test pages from harness/pages, a /config.js with the project key (empty key = analytics off),
and records every request that posthog-js sends. It decodes the body the way posthog-js sends it
(plain JSON, gzip-js, or base64 in a form field) and appends one JSON line per event to the record file.
Every request path is also logged, so a check can show that nothing else was asked for (no session
recording, no feature flags, no surveys).

Usage: python3 standin/capture_server.py --port 8082 --record runs/events.jsonl [--key phc_...] [--pages DIR]
--pages serves another folder in place of harness/pages, such as the showcase's own build (out/).
"""
import argparse
import base64
import gzip
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "harness" / "pages"
LOCK = threading.Lock()


def decode_body(raw: bytes, query: dict, content_type: str):
    compression = (query.get("compression") or [""])[0]
    if compression == "gzip-js" or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    text = raw.decode("utf-8", "replace")
    if "application/x-www-form-urlencoded" in content_type or text.startswith("data="):
        form = parse_qs(text)
        data = (form.get("data") or [""])[0]
        if (form.get("compression") or [""])[0] == "base64" or not data.lstrip().startswith(("{", "[")):
            data = base64.b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
        text = data
    body = json.loads(text) if text.strip() else []
    if isinstance(body, dict) and "batch" in body:
        return body["batch"]
    return body if isinstance(body, list) else [body]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(self.server_pages), **kwargs)

    def log_message(self, fmt, *args):
        pass

    def note(self, method, cookies=None):
        with LOCK, open(self.server.paths_file, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"method": method, "path": self.path, "cookie": self.headers.get("Cookie")}) + "\n")

    def do_GET(self):
        self.note("GET")
        path = urlsplit(self.path).path
        if path == "/config.js":
            body = ("window.HARNESS = " + json.dumps({"key": self.server.key, "host": f"http://127.0.0.1:{self.server.server_port}/ingest"}) + ";\n").encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path.startswith("/ingest"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{}")
            return
        super().do_GET()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def do_POST(self):
        self.note("POST")
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        parts = urlsplit(self.path)
        events = []
        if parts.path.startswith("/ingest"):
            try:
                events = decode_body(raw, parse_qs(parts.query), self.headers.get("Content-Type", ""))
            except Exception as exc:  # keep the raw body so a failed decode can be looked at
                events = [{"decode_error": str(exc), "raw_base64": base64.b64encode(raw[:2000]).decode()}]
            with LOCK, open(self.server.record, "a", encoding="utf-8", newline="\n") as f:
                for event in events:
                    f.write(json.dumps({"endpoint": parts.path, "event": event}) + "\n")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(b'{"status":1}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8082)
    ap.add_argument("--record", default="runs/events.jsonl")
    ap.add_argument("--key", default="")
    ap.add_argument("--pages", default=str(PAGES))
    args = ap.parse_args()
    Handler.server_pages = Path(args.pages)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.key = args.key
    server.record = Path(args.record)
    server.record.parent.mkdir(parents=True, exist_ok=True)
    server.paths_file = server.record.with_suffix(".paths.jsonl")
    print(f"stand-in on http://127.0.0.1:{server.server_port}/ key={'set' if args.key else 'empty (analytics off)'}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
