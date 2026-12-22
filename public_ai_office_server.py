#!/usr/bin/env python3
"""Public web host for the self-contained AI Trading Office."""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


TTSHARE_API_BASE = os.environ.get(
    "TTSHARE_API_BASE", "http://ts.mintree.site:9091"
).rstrip("/")
ALLOWED_API_NAMES = {"news", "major_news", "us_daily"}
MAX_REQUEST_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
RATE_LIMIT_PER_MINUTE = 120
RATE_LIMIT_WINDOW_SECONDS = 60
RATE_LIMIT_LOCK = threading.Lock()
REQUEST_TIMES: dict[str, deque[float]] = defaultdict(deque)
OFFICE_FILE = Path(__file__).with_name("ai-office.html")


def allow_request(client_ip: str) -> bool:
    now = time.monotonic()
    with RATE_LIMIT_LOCK:
        if len(REQUEST_TIMES) > 10_000:
            expired = [
                ip for ip, history in REQUEST_TIMES.items()
                if not history or now - history[-1] >= RATE_LIMIT_WINDOW_SECONDS
            ]
            for ip in expired:
                REQUEST_TIMES.pop(ip, None)
        timestamps = REQUEST_TIMES[client_ip]
        while timestamps and now - timestamps[0] >= RATE_LIMIT_WINDOW_SECONDS:
            timestamps.popleft()
        if len(timestamps) >= RATE_LIMIT_PER_MINUTE:
            return False
        timestamps.append(now)
        return True


class Handler(BaseHTTPRequestHandler):
    server_version = "AITradingOffice/1.0"

    def log_message(self, fmt: str, *args: object) -> None:
        # Never log request bodies, which may contain a visitor's API key.
        super().log_message(fmt, *args)

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(
        self,
        status: int,
        payload: dict[str, str],
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self._send(
            status,
            json.dumps(payload).encode("utf-8"),
            "application/json; charset=utf-8",
            extra_headers,
        )

    def do_GET(self) -> None:
        if urlsplit(self.path).path not in {"/", "/ai-office.html"}:
            self._json(404, {"error": "not_found"})
            return
        try:
            body = OFFICE_FILE.read_bytes()
        except OSError:
            self._json(500, {"error": "office_page_unavailable"})
            return
        self._send(200, body, "text/html; charset=utf-8")

    def do_HEAD(self) -> None:
        if urlsplit(self.path).path not in {"/", "/ai-office.html"}:
            self._json(404, {"error": "not_found"})
            return
        try:
            body = OFFICE_FILE.read_bytes()
        except OSError:
            self._json(500, {"error": "office_page_unavailable"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/ttshare":
            self._json(404, {"error": "not_found"})
            return
        if not allow_request(self.client_address[0]):
            self._json(
                429,
                {"error": "rate_limit_exceeded"},
                {"Retry-After": str(RATE_LIMIT_WINDOW_SECONDS)},
            )
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": "invalid_content_length"})
            return
        if length <= 0 or length > MAX_REQUEST_BYTES:
            self._json(413 if length > MAX_REQUEST_BYTES else 400, {"error": "invalid_body_size"})
            return

        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"error": "invalid_json"})
            return
        if not isinstance(payload, dict):
            self._json(400, {"error": "invalid_payload"})
            return

        api_name = str(payload.get("api_name") or "").strip()
        auth_code = str(payload.get("auth_code") or "").strip()
        params = payload.get("params")
        if api_name not in ALLOWED_API_NAMES or not auth_code or not isinstance(params, dict):
            self._json(400, {"error": "invalid_api_request"})
            return

        upstream_body = json.dumps({
            "api_name": api_name,
            "auth_code": auth_code,
            "params": params,
        }).encode("utf-8")
        request = Request(
            f"{TTSHARE_API_BASE}/api",
            data=upstream_body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "ai-trading-office-public/1.0",
            },
        )
        try:
            with urlopen(request, timeout=25) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
                if len(body) > MAX_RESPONSE_BYTES:
                    self._json(502, {"error": "upstream_response_too_large"})
                    return
                self._send(response.status, body, "application/json; charset=utf-8")
        except HTTPError as error:
            body = error.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                self._json(502, {"error": "upstream_response_too_large"})
                return
            self._send(error.code, body, "application/json; charset=utf-8")
        except (TimeoutError, URLError, OSError):
            self._json(502, {"error": "ttshare_upstream_unavailable"})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8767")))
    default_host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    parser.add_argument("--host", default=default_host)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Serving AI Trading Office on {args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
