#!/usr/bin/env python3
"""The read API the SDK recordings run against: a coffee-shop project in three releases.

    scripts/recording/demo_server.py [--port 8790]

The recordings in assets/ show an installed app taking a wording fix and refusing
a breaking change. They need a server whose latest release can be moved on cue,
and the same release served again on every run. This serves the real read API's
three endpoints, with its headers, from bodies a Localaze server returned for a
real project (content/, and content/NOTES.md for how they were made):

    GET /api/v1/read/manifest[?version=x.y.z]
    GET /api/v1/read/version
    GET /api/v1/read/translations/{lang}?format=resolved[&version=x.y.z]

    1.0.0  what the app is generated from
    1.0.1  PATCH  checkout.cta: "Buy now" becomes "Order for pickup"
    2.0.0  MAJOR  order.ready takes a third parameter, {$counter}

Two control endpoints, under /control/ so the difference from the real server is
plain, stand for pressing Release in the web app:

    GET /control/release/<version>   that release becomes the latest
    GET /control/state               which release is the latest

The key is demo-key. It listens on the loopback interface only; the iOS simulator
and the Android emulator's 10.0.2.2 both arrive there. No dependencies.
"""
import argparse
import json
import pathlib
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

CONTENT = pathlib.Path(__file__).resolve().parent / "content"
KEY = "demo-key"
RELEASES = ["1.0.0", "1.0.1", "2.0.0"]
latest = RELEASES[0]


def body(version: str, name: str) -> bytes | None:
    path = CONTENT / version / name
    return path.read_bytes() if path.is_file() else None


class Handler(BaseHTTPRequestHandler):
    server_version = "localaze-demo"

    def log_message(self, format: str, *args) -> None:  # one line per request, on stdout
        print(f"  {self.command} {self.path} {args[1] if len(args) > 1 else ''}", flush=True)

    def send(self, status: int, payload: bytes | None = None, etag: str | None = None,
             content_type: str = "application/json") -> None:
        self.send_response(status)
        # The web SDK calls from a page on another port; the real server answers
        # browsers under the workspace's web-origin policy.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "X-Localaze-Key, If-None-Match, Accept")
        self.send_header("Access-Control-Expose-Headers", "ETag")
        if etag:
            self.send_header("ETag", etag)
        if payload is not None:
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if payload is not None:
            self.wfile.write(payload)

    def do_OPTIONS(self) -> None:
        self.send(200)

    def do_GET(self) -> None:
        global latest
        url = urlparse(self.path)
        query = {name: values[0] for name, values in parse_qs(url.query).items()}
        segments = [s for s in url.path.split("/") if s]

        if segments[:1] == ["control"]:
            if segments[1:2] == ["release"] and len(segments) == 3 and segments[2] in RELEASES:
                latest = segments[2]
                print(f"\n  ▸ {latest} is now the latest release\n", flush=True)
            elif segments[1:] != ["state"]:
                return self.send(404, b'{"detail":"try /control/state or /control/release/<version>"}')
            return self.send(200, json.dumps({"latest": latest, "releases": RELEASES}).encode())

        if self.headers.get("X-Localaze-Key") != KEY:
            return self.send(401, b'{"detail":"Missing or unknown X-Localaze-Key"}')

        version = query.get("version", latest)
        if version not in RELEASES:
            return self.send(404, json.dumps({"detail": f"No release {version}"}).encode())

        if url.path == "/api/v1/read/manifest":
            return self.send(200, body(version, "manifest.json"))
        if url.path == "/api/v1/read/version":
            return self.send(200, body(latest, "version.json"))
        if segments[:4] == ["api", "v1", "read", "translations"] and len(segments) == 5:
            payload = body(version, f"translations-{segments[4]}.json")
            if payload is None:
                return self.send(404, b'{"detail":"No such language"}')
            # Version-scoped, as the real server's is.
            etag = f'"{version}-{segments[4]}"'
            if self.headers.get("If-None-Match") == etag:
                return self.send(304, etag=etag)
            return self.send(200, payload, etag=etag)
        return self.send(404, b'{"detail":"Not found"}')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--host", default="127.0.0.1")
    port = parser.parse_args().port
    host = parser.parse_args().host
    missing = [f"{v}/{n}" for v in RELEASES for n in ("manifest.json", "version.json", "translations-en.json")
               if not (CONTENT / v / n).is_file()]
    if missing:
        sys.exit(f"Missing content: {', '.join(missing)}")
    print(f"Coffee shop read API on http://{host}:{port}, key {KEY}; latest release {latest}", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()
