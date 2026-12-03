"""
stt-proxy: a pass-through in front of Vexa's hosted transcription service.

Why it exists (13-14 Nov 2026, Clerkr's Vexa spike): transcription.vexa.ai now
answers 400 "External transcription requires an Idempotency-Key header of 1 to
255 characters" to calls made with a vxa_tx_ key, and the Vexa bot (v0.12.28,
and upstream main as of 4 Nov) sends only Authorization and Content-Type. This
proxy forwards every request unchanged and, when the caller sent no
Idempotency-Key, adds one: the SHA-256 of the request body, so a retried chunk
carries the same key and a different chunk a different one.

It logs one line per request: method, path, status, body size, duration. Never
headers, never the body (meeting audio).

Standard library only. Listens on [::]:$PORT (Railway's private network is
IPv6). UPSTREAM defaults to https://transcription.vexa.ai.
"""

import hashlib
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = os.environ.get("UPSTREAM", "https://transcription.vexa.ai").rstrip("/")
PORT = int(os.environ.get("PORT", "8080"))
TIMEOUT_S = float(os.environ.get("UPSTREAM_TIMEOUT_S", "60"))
MAX_BODY = 50 * 1024 * 1024
FORWARD = ("authorization", "content-type", "accept", "idempotency-key", "user-agent")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # silence the default access log
        pass

    def _send(self, status, body, content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _proxy(self):
        started = time.monotonic()
        if self.path == "/proxy-health":
            self._send(200, b'{"status":"ok","service":"stt-proxy"}')
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            self._send(413, b'{"detail":"body too large"}')
            return
        body = self.rfile.read(length) if length else b""
        headers = {k: v for k, v in self.headers.items() if k.lower() in FORWARD}
        added = False
        if self.command == "POST" and not any(k.lower() == "idempotency-key" for k in headers):
            headers["Idempotency-Key"] = "sha256-" + hashlib.sha256(body).hexdigest()
            added = True
        req = urllib.request.Request(
            UPSTREAM + self.path, data=body if self.command == "POST" else None,
            headers=headers, method=self.command,
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as res:
                status, out = res.status, res.read()
                ctype = res.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as err:
            status, out = err.code, err.read()
            ctype = err.headers.get("Content-Type", "application/json")
        except Exception as err:  # upstream unreachable or timed out
            status, out, ctype = 502, b'{"detail":"stt-proxy: upstream failed"}', "application/json"
            print(f"upstream error {type(err).__name__}", file=sys.stderr, flush=True)
        self._send(status, out, ctype)
        ms = int((time.monotonic() - started) * 1000)
        print(f"{self.command} {self.path} -> {status} in={len(body)}B out={len(out)}B "
              f"key_added={added} {ms}ms", flush=True)

    do_GET = _proxy
    do_POST = _proxy


class DualStackServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6
    daemon_threads = True

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


if __name__ == "__main__":
    print(f"stt-proxy listening on [::]:{PORT} -> {UPSTREAM}", flush=True)
    DualStackServer(("::", PORT), Handler).serve_forever()
