import base64
import hashlib
import math
import time
from html.parser import HTMLParser
from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

FREE_ATTEMPTS = 5
WAITS = (60, 120, 240, 480, 900)
FORGET_AFTER = 60 * 60
MAX_CLIENTS = 10_000

HEADERS = {
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "same-origin",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
}


def client_address(request: Request) -> str:
    try:
        address = ip_address(request.client.host)
    except (AttributeError, ValueError):
        return "unknown"
    if address.version == 6 and not address.ipv4_mapped:
        return str(ip_network((address, 64), strict=False))
    return str(getattr(address, "ipv4_mapped", None) or address)


class Throttle:
    def __init__(self):
        self.clients: dict[str, tuple[int, float, float]] = {}

    def attempt(self, client: str) -> None:
        """Counts as a failure until clear() is called, so parallel guesses cannot slip through."""
        now = time.monotonic()
        failures, last, blocked_until = self.clients.get(client, (0, now, now))
        if now < blocked_until:
            seconds = math.ceil(blocked_until - now)
            minutes = math.ceil(seconds / 60)
            raise HTTPException(
                429,
                f"Too many attempts. Try again in {minutes} {'minute' if minutes == 1 else 'minutes'}",
                {"Retry-After": str(seconds)},
            )
        failures = failures + 1 if now - last < FORGET_AFTER else 1
        wait = WAITS[min(failures - FREE_ATTEMPTS, len(WAITS) - 1)] if failures >= FREE_ATTEMPTS else 0
        self.clients.pop(client, None)
        self.clients[client] = (failures, now, now + wait)
        if len(self.clients) > MAX_CLIENTS:
            del self.clients[next(iter(self.clients))]

    def clear(self, client: str) -> None:
        self.clients.pop(client, None)


def is_cross_site(scope: Scope) -> bool:
    if scope["method"] in ("GET", "HEAD", "OPTIONS"):
        return False
    headers = Headers(scope=scope)
    if site := headers.get("sec-fetch-site"):
        return site not in ("same-origin", "none")
    # Browsers leave out Sec-Fetch-Site on plain http
    origin = headers.get("origin")
    return origin is not None and urlsplit(origin).netloc != headers.get("host")


class SecurityMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in HEADERS.items():
                    headers.setdefault(name, value)
                if scope["path"].startswith("/api/"):
                    headers.setdefault("cache-control", "no-store")
            await send(message)

        app = self.app
        if is_cross_site(scope):
            app = JSONResponse({"detail": "This request came from another website and was blocked"}, 403)
        await app(scope, receive, send_with_headers)


class InlineScripts(HTMLParser):
    def __init__(self, html: str):
        super().__init__()
        self.scripts: list[str] = []
        self.inside = False
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.inside = tag == "script" and "src" not in dict(attrs)
        if self.inside:
            self.scripts.append("")

    def handle_endtag(self, tag):
        self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.scripts[-1] += data


def page_policy(html: str) -> str:
    digests = [hashlib.sha256(script.encode()).digest() for script in InlineScripts(html).scripts]
    scripts = " ".join(["'self'", *(f"'sha256-{base64.b64encode(digest).decode()}'" for digest in digests)])
    return (
        f"default-src 'self'; script-src {scripts}; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
