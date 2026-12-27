"""Rate limits per client address (RATE_LIMIT, "100/minute"), across every route but the probes.

An ASGI middleware (see app/main.py): it counts each request before routing and before the body is read, so every
route is covered however it was added (on the app, on a router, on a router inside another), and an unknown path or
a malformed body counts too. A request over the limit answers 429 with `Retry-After`.

Counts live in RATE_LIMIT_STORAGE_URL: memory:// is per process; redis://host:6379/0 shares them between processes.
https://limits.readthedocs.io/
"""

import math
import time
from collections.abc import Iterable

from limits import parse, storage, strategies
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from app.problems import problem


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp, rate: str, storage_url: str, exempt: Iterable[str] = ()) -> None:
        self.app = app
        self.limit = parse(rate)
        self.limiter = strategies.MovingWindowRateLimiter(storage.storage_from_string(storage_url))
        self.exempt = frozenset(exempt)  # exact paths, never limited: the probes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in self.exempt:
            await self.app(scope, receive, send)
            return
        # Behind a proxy, run with --forwarded-allow-ips so this is the client's address, not the proxy's.
        client = scope["client"][0] if scope.get("client") else "unknown"
        if self.limiter.hit(self.limit, client):
            await self.app(scope, receive, send)
            return
        reset = self.limiter.get_window_stats(self.limit, client).reset_time
        response = problem(Request(scope), 429, f"Too many requests: {self.limit}.", "rate_limited")
        response.headers["Retry-After"] = str(max(1, math.ceil(reset - time.time())))
        await response(scope, receive, send)
