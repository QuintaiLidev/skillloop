"""Opt-in single-process login boundary, before FastAPI parses API bodies."""
from collections import deque
import re
import secrets
from threading import Lock
from time import monotonic
from urllib.parse import parse_qsl

from fastapi import HTTPException, Request
from starlette.datastructures import MutableHeaders
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.auth import matches, security
from app.core.config import Settings, get_settings

COOKIE = "__Host-skillloop"
TTL = 8 * 3600
WINDOW = 300
MAX_FAILURES = 10
MAX_SOURCES = 1024
MAX_SESSIONS = 8
SAFE = {"GET", "HEAD", "OPTIONS"}
COOKIE_OPTIONS = dict(path="/", secure=True, httponly=True, samesite="strict")

PAGE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>登录 · SkillLoop</title>
<style>
body{background:#f6f7f9;color:#17202a;font:17px/1.5 system-ui;margin:6vh auto;padding:1rem;max-width:24rem}
main{padding:1.5rem;background:white;border-radius:1rem}
h1{margin:0;color:#15584c}label{display:block;margin-top:1rem}
input,button{box-sizing:border-box;width:100%;padding:.8rem;font:inherit;border:1px solid #788683;border-radius:.5rem}
button{background:#15584c;color:white;margin-top:1.5rem}p{color:#962322}
</style></head><body><main><h1>SkillLoop</h1>
<!--error-->
<form action="/login" method="post">
<label for="user">用户名</label>
<input id="user" name="username" autocomplete="username" autocapitalize="none" spellcheck="false" required maxlength="256">
<label for="pass">密码</label>
<input id="pass" type="password" name="password" autocomplete="current-password" required maxlength="1024">
<button type="submit">登录</button></form></main></body></html>"""


def error(code: int) -> Response:
    return JSONResponse({"detail": "Authentication required." if code == 401 else "Request denied."},
                        status_code=code)


async def read_form(request: Request) -> dict[str, str] | None:
    types = request.headers.getlist("content-type")
    if len(types) != 1 or types[0].lower() != "application/x-www-form-urlencoded":
        return None
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 16384:
            return None
        data.extend(chunk)
    try:
        raw = data.decode("ascii")
        if re.search(r"%(?![0-9a-fA-F]{2})", raw):
            return None
        fields = dict(parse_qsl(raw, strict_parsing=True, keep_blank_values=True,
                                errors="strict", max_num_fields=2))
    except ValueError:
        return None
    if set(fields) != {"username", "password"}:
        return None
    if len(fields["username"]) > 256 or len(fields["password"]) > 1024:
        return None
    if any(not value or not value.isprintable() for value in fields.values()):
        return None
    return fields


class WebLogin:
    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.settings = settings
        self.origin = settings.web_origin or ""
        self.lock = Lock()
        self.sessions: dict[str, float] = {}
        self.failures: dict[str, deque[float]] = {}

    def verify(self, request: Request, username: str, password: str) -> int:
        # Only ASGI transport identity. The proxy must strip untrusted headers.
        source = request.client.host if request.client else "<unknown>"
        with self.lock:
            now = monotonic()
            for host, attempts in list(self.failures.items()):
                while attempts and attempts[0] <= now - WINDOW:
                    attempts.popleft()
                if not attempts:
                    del self.failures[host]
            if len(self.failures.get(source, ())) >= MAX_FAILURES:
                return 429
            if matches(self.settings, username, password):
                return 200
            failures = self.failures.pop(source, deque(maxlen=MAX_FAILURES))
            if len(self.failures) >= MAX_SOURCES:
                del self.failures[next(iter(self.failures))]
            failures.append(now)
            self.failures[source] = failures
            return 401

    def issue(self, old: str) -> Response:
        token = secrets.token_urlsafe(32)
        with self.lock:
            self.sessions.pop(old, None)
            if len(self.sessions) >= MAX_SESSIONS:
                del self.sessions[next(iter(self.sessions))]
            self.sessions[token] = monotonic() + TTL
        response = RedirectResponse("/app", 303)
        response.set_cookie(COOKIE, token, max_age=TTL, **COOKIE_OPTIONS)
        return response

    async def authorize(self, request: Request) -> Response | None:
        path = request.scope["path"]
        method = request.method
        headers = request.headers
        if method == "GET" and path in {"/", self.settings.api_v1_prefix + "/health"}:
            return None
        if get_settings() is not self.settings:
            with self.lock:
                self.sessions.clear()
            return error(503)
        if request.scope["scheme"] != "https" or headers.getlist("host") != [self.origin[8:]]:
            return error(403)

        # Browser POSTs must carry the configured Origin, even for login.
        # No fallback to Referer, Host, forwarded headers or "null".
        same = headers.getlist("origin") == [self.origin]
        token = request.cookies.get(COOKIE, "")
        if path == "/login":
            if request.scope["query_string"]:
                return error(400)
            if method == "GET":
                return HTMLResponse(PAGE)
            if method != "POST" or not same:
                return error(403)
            fields = await read_form(request)
            if fields is None:
                return error(400)
            result = self.verify(request, **fields)
            if result == 200:
                return self.issue(token)
            message = "请稍后重试" if result == 429 else "用户名或密码错误"
            return HTMLResponse(PAGE.replace("<!--error-->", f'<p role="alert">{message}</p>'), result)

        if path == "/logout":
            if method != "POST" or not same:
                return error(403)
            with self.lock:
                self.sessions.pop(token, None)
            response = RedirectResponse("/login", 303)
            response.delete_cookie(COOKIE, **COOKIE_OPTIONS)
            return response

        if "authorization" in headers:
            if len(headers.getlist("authorization")) != 1:
                return error(401)
            try:
                credentials = await security(request)
            except HTTPException:
                return error(401)
            if not credentials:
                return error(401)
            if method not in SAFE and ("origin" in headers or "sec-fetch-site" in headers) and not same:
                return error(403)
            result = self.verify(request, credentials.username, credentials.password)
            if result != 200:
                return error(result)
        else:
            with self.lock:
                valid = self.sessions.get(token, 0) > monotonic()
            if not valid:
                if method == "GET" and path == "/app":
                    return RedirectResponse("/login", 303)
                return error(401)
            if method not in SAFE and not same:
                return error(403)
            request.state.via_session = True
        request.state.web_authenticated = True
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def protected_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["Referrer-Policy"] = "same-origin"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                if scope["path"] == "/login":
                    headers["Content-Security-Policy"] = (
                        "default-src 'none'; style-src 'unsafe-inline'; "
                        "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
                    )
            await send(message)

        response = await self.authorize(Request(scope, receive))
        handler = response if response is not None else self.app
        await handler(scope, receive, protected_send)
