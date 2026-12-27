# How the FastAPI pack limits requests on every route, including routes in routers (#93)

Date: 2026-12-28   Needs: the G7 default rate limit applies to every route of a generated FastAPI backend, however the route was added (the repo says to add each part of the API with `include_router`); the probes stay unlimited; the limit and its storage still come from `RATE_LIMIT` and `RATE_LIMIT_STORAGE_URL`; a 429 is still an RFC 9457 problem with `code: rate_limited` and `Retry-After`; no new dependency beyond what is already installed; no use of FastAPI's private classes.

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| Keep slowapi 0.1.10 (`SlowAPIASGIMiddleware`, `default_limits`) | The middleware finds the handler by looking for an `endpoint` on the app's top-level routes. With FastAPI 0.169.0 a router added with `include_router` is one `_IncludedRouter` route with no `endpoint`, so its routes are never limited (reproduced: app route 200, 429, 429; router route 200, 200, 200). Reported upstream as [slowapi#281](https://github.com/laurentS/slowapi/issues/281), "Slowapi default rate limits not working with fastapi>=0.137.0 with routers", open since 2026-07-17 | MIT | last release 0.1.10 |
| Keep slowapi and find the handler through `_IncludedRouter` | Works only through FastAPI's private `_IncludedRouter.effective_candidates()`, which changed in 0.165 to 0.169 ([fastapi#16803](https://github.com/fastapi/fastapi/issues/16803), [#17039](https://github.com/fastapi/fastapi/issues/17039)) | n/a | n/a |
| A FastAPI app dependency that calls `limits` 5.8.0 directly | App-level `dependencies=[...]` run after routing for every route, including routes from nested routers. The matched `APIRoute` and its `endpoint` are in `request.scope["route"]` (checked with FastAPI 0.169.0). `limits` gives `parse("100/minute")`, `storage_from_string("memory://" or "redis://...")` and `MovingWindowRateLimiter.hit()` / `get_window_stats()`; it is what slowapi itself uses. But a dependency runs after FastAPI reads and validates the body, so a malformed body is answered 422 without being counted | MIT ([PyPI](https://pypi.org/project/limits/), 5.8.0 released 2026-02-05) | yes |
| **A pure ASGI middleware on `limits`, one count per client** | Runs before routing and before the body is read; needs no route, so included routers cannot hide from it; exempts the probes by exact path. Gives up slowapi's per-route default counts | MIT | yes |

## Findings

- FastAPI 0.169.0 wraps routes from `include_router` in `_IncludedRouter` (a private class); neither the route nor the child scope from `matches()` carries an `endpoint` before routing (checked 2026-12-28).
- In a dependency, `request.scope["route"].path` of a nested route lacks the outer prefix (`/things/{thing_id}` for `/api/v1/things/{thing_id}`). A per-path count in a middleware could be dodged by changing path values, so the middleware counts per client.
- Checked with a paused PostgreSQL 18 (2026-12-28): `/readyz` answers 503 in 3.0 s on every probe, and the process's thread count stays flat across probes.
- `limits` 5.8.0 is already installed in every generated FastAPI backend as slowapi's dependency, so swapping adds nothing new.

## Not verified

- The Redis storage was not run in this check; `storage_from_string` handles it in the same way as `memory://`.

## Recommendation

A small `app/rate_limit.py`: a pure ASGI middleware on `limits`, one count per client, the probes exempt by path, the 429 written as a problem. Runner-up: the app dependency, rejected because malformed bodies escape it. Waiting for slowapi#281 is rejected because generated backends ship today with an unprotected API.
