# 0032: The FastAPI pack limits requests in its own middleware on `limits`, not slowapi's (#93)

- Status: Proposed
- Date: 2026-12-28
- Issue: #93
- Research: [docs/research/2026-12-28-fastapi-rate-limit.md](../research/2026-12-28-fastapi-rate-limit.md)
- Changes: the FastAPI row of [docs/research/2026-12-27-api-foundation.md](../research/2026-12-27-api-foundation.md) (slowapi 0.1.10)

## Context

The #82 trial found that the G7 rate limit in a generated FastAPI backend never applies to routes added with `include_router`, which is how the repo says to add every part of the API. slowapi's middleware cannot see those routes with FastAPI 0.137 and later (slowapi#281, open). Its test missed this because it added its route to the app directly.

## Decision

1. `app/rate_limit.py` holds `RateLimitMiddleware`, a pure ASGI middleware added in `create_app`. It counts each request per client address with `limits` (moving window) before routing and before the body is read, and answers 429 as an RFC 9457 problem (`code: rate_limited`) with `Retry-After`.
2. The count is per client across the whole API, not per route: a middleware cannot see the route of an included router (that is the bug), and a per-path count could be dodged by changing path values. `RATE_LIMIT` keeps its meaning, "requests per client address".
3. The probes' exact paths (`health.PATHS`) are never counted.
4. `RATE_LIMIT_STORAGE_URL` keeps its meaning. The pack pins `limits==5.8.0` in place of `slowapi==0.1.10`.
5. The tests add routes with `include_router`, also a router inside a router, and check that a malformed body and an unknown path count too.
6. In the same change, from the same issue: the engine sets a connect timeout and a statement timeout for each driver. `/readyz` gives its checks one deadline (3 s) on a small pool of its own, and a check still running from an earlier probe is waited on, not started again, so a database that hangs gives 503 in 3 s and never piles up threads.

## Options considered

- Keep slowapi: the bug is upstream and open.
- Find the handler through FastAPI's `_IncludedRouter`: depends on a private class that changed three times in 2026.
- An app dependency (`FastAPI(dependencies=[...])`) on `limits`, keyed per route: tried first. It runs after FastAPI has read and validated the body, so malformed bodies were never counted (found by the security review of the first version).

## Consequences

- Every request but the probes is counted, whatever route it reaches, before any work is done for it.
- One count per client for the whole API: a busy client of many routes reaches the limit sooner than with slowapi's per-route defaults. Raise `RATE_LIMIT`, or add a stricter limit to a route (login) in code.
- The `X-RateLimit-*` headers slowapi added to every answer are gone; a 429 still has `Retry-After`.
- With Redis storage the count is a blocking call on the event loop (a few milliseconds); `limits.aio` would need another Redis client.
- One small module to keep, about 40 lines, in place of a dependency.
