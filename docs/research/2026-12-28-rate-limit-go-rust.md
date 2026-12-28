# How the Go and Rust packs limit requests per client, and bound their database statements (#100)

Date: 2026-12-28   Needs: the G7 default rate limit (`RATE_LIMIT_PER_MINUTE`, default 100, as the NestJS and Fastify packs read it) in the Go (Huma on `net/http`) and Rust (axum 0.8) starters; it covers every route of `/api/v1` however it was added, and unknown paths too; the probes (`/healthz`, `/readyz`) are never limited; a 429 is an RFC 9457 problem with `code: rate_limited` and `Retry-After`; a test sends requests through the real router; the smallest well-maintained dependency, never vendored. Also a 30 s statement timeout on the pgx and sqlx pools.

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| **Go: `golang.org/x/time/rate` 0.16.0, one token bucket per client in our middleware** | The Go project's own extended library. `rate.NewLimiter(rate.Every(time.Minute/n), n)` is n at once then one every 1/n minute; `ReserveN(now, 1).DelayFrom(now)` gives the wait for `Retry-After`, and `CancelAt` gives the token back. Keyed buckets and their clean-up are ours (about 60 lines). `go.mod` asks for Go 1.26.0, below the pack's 1.27.5 ([proxy.golang.org](https://proxy.golang.org/golang.org/x/time/@v/v0.16.0.mod)) | BSD-3-Clause ([LICENSE](https://github.com/golang/time/blob/master/LICENSE)) | v0.16.0 released 2026-08-19 ([proxy.golang.org @latest](https://proxy.golang.org/golang.org/x/time/@latest)); repo pushed 2026-09-08 |
| Go: a middleware library on top of it (`tollbooth`, `httprate`) | Adds a module and its own dependencies for what `x/time/rate` plus a map does; not checked in depth | n/a | n/a |
| Go: no dependency, a fixed window counter | Smallest, but a fixed window lets 2n requests through around a window edge, and it is code we would own alone | n/a | n/a |
| **Rust: `governor` 0.10.4, keyed (`RateLimiter::hashmap`), in our axum middleware** | GCRA, one state per key; `check_key` returns `NotUntil`, whose `wait_time_from(clock.now())` gives `Retry-After`; `retain_recent()` drops keys whose bucket is full again. With `default-features = false, features = ["std"]` it pulls 5 new crates (nonzero_ext, spinning_top, portable-atomic, futures-timer, web-time; the rest are in the tree already) and no dashmap, quanta or rand ([crates.io features](https://crates.io/api/v1/crates/governor/0.10.4)) | MIT ([crates.io](https://crates.io/crates/governor)) | 0.10.4 released 2025-12-16; repo pushed 2026-08-24, not archived, 42 open issues ([GitHub API](https://api.github.com/repos/boinkor-net/governor)); 106 M downloads |
| Rust: `tower_governor` 0.8.0 (a tower layer on governor) | Its default key extractor reads the peer address from `ConnectInfo` and fails the request when it is missing, so `Router::oneshot` tests need extra wiring; `SmartIpKeyExtractor` reads `X-Forwarded-For` / `Forwarded` as the client sent them (both from its README, not run). Adds `forwarded-header-value`, `pin-project`, `thiserror` on top of governor (with its default features) | MIT OR Apache-2.0 | 0.8.0 released 2025-08-14, the last push that day ([GitHub API](https://api.github.com/repos/benwis/tower-governor)) |

## Findings

- Both limiters wrap the whole router (Go: around the `ServeMux`; Rust: `Router::layer`, which, unlike `route_layer`, runs for the fallback too), so they count each request before routing: a route added in `register` / `api::router`, a router mounted later and an unknown path are all counted. The probes are skipped by exact path.
- They sit inside the request-id, CORS and security-header middleware, so a 429 carries `X-Request-ID`, the security headers and CORS headers (a browser can read it).
- The client is the connection's address. Behind a load balancer every request would come from it, so both packs read `TRUST_PROXY=true` (the variable the Fastify pack already has) and then take the **last** `X-Forwarded-For` entry, the one the load balancer appended; earlier entries come from the client. axum gets the peer address only when served with `into_make_service_with_connect_info::<SocketAddr>()`, which `app::serve` now does.
- Counts are per process in both, as in every pack but FastAPI: n instances give a client n times the limit. The generated docs say so.
- Checked 2026-12-28 with `go test -race` and `cargo test` in the generated projects: 1 request a minute, the second to `/api/v1/schema` and to `/api/v1/nowhere` answer 429 `rate_limited` with `Retry-After`; `/healthz` and `/readyz` answer 200 three times after; the Rust test also over real TCP connections. golangci-lint v2.16.0, `cargo clippy -D warnings` and `cargo fmt --check` pass.
- Statement timeouts. pgx: `ConnConfig.RuntimeParams["statement_timeout"] = "30000"` unless the URL sets it, and `ConnectTimeout` 5 s unless the URL sets `connect_timeout`. sqlx 0.9.1: `PgConnectOptions::options([("statement_timeout", "30s")])` unless the URL's `options` already sets it, then `connect_lazy_with`. Checked 2026-12-28 against `postgres:18-alpine`: `SELECT pg_sleep(40)` fails after 30.0 s (Go) and 30.1 s (Rust) with SQLSTATE 57014, "canceling statement due to statement timeout".
- NestJS and Fastify probe pools: `pg`'s client-side `query_timeout: 2000` (a server-side `statement_timeout` does not help when the server is paused), `mysql2`'s per-query `timeout`, `ioredis`'s `commandTimeout`. Checked 2026-12-28 with the generated Fastify project: with PostgreSQL paused (`docker pause`) on an open pooled connection, the check fails after 2002 ms ("Query read timeout").

## Not verified

- The `mysql2` and `ioredis` timeouts were type-checked only where the test profile selects them (Redis); MySQL was not run.
- No load test: the per-client maps are swept of idle clients (Go once a minute, Rust every 1024 requests), not measured under many clients.

## Recommendation

Go: `golang.org/x/time/rate` v0.16.0 in `internal/httpx/ratelimit.go`. Rust: `governor` =0.10.4 with only the `std` feature, in `src/middleware.rs`. Runner-up for Rust: `tower_governor`, rejected for its failure on a missing `ConnectInfo` and its header extractor that trusts what the client sends; our middleware is about 80 lines on the same crate. A shared store (Redis) stays a later choice for teams that run several instances.
