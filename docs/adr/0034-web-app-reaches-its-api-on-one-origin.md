# 0034: A generated web app reaches its API on its own origin, through a proxy (#103)

- Status: Proposed
- Date: 2026-12-28
- Issue: #103 (item 1)
- Research: [docs/research/2026-12-28-one-origin-api.md](../research/2026-12-28-one-origin-api.md)

## Context

The Django + Angular trial (#103) found the web app calling the API on another origin (`http://localhost:8000` from
`http://localhost:4200`), with CORS off. Every call from the browser failed, and session cookies and CSRF could
never work without credentialed CORS.

## Decision

1. The browser calls relative `/api/...`; the web app's own server forwards `/api/**` to the backend. CORS stays off.
2. One server-only variable, `API_PROXY_TARGET`: the backend's origin with no path. No public API URL variable is
   built into the app any more.
3. Per pack:
   - React + Vite: `server.proxy` in `vite.config.ts` (`vite preview` inherits it), `changeOrigin: false`.
   - Angular: `proxy.conf.mjs`, set as `serve.options.proxyConfig` by a `create.after` step.
   - Both images: nginx renders `nginx/api.conf.template` at container start (the nginx image's envsubst, into
     `/tmp`, filtered to two names) with a `resolver` and `proxy_pass $variable`, so nginx starts while the backend is
     down. Without `API_PROXY_TARGET` nginx refuses to start: a loud failure, not a silent wrong default.
   - Nuxt, Next.js, SvelteKit: an `/api/[...path]` server route, the same in dev and production. It drops hop-by-hop
     headers, keeps `Content-Length` (Django's runserver cannot read a chunked body), answers 502 problem+json when
     the backend is down, and reads the target per request. Next.js uses a route handler, not `proxy.ts`: a
     `NextResponse.rewrite` cut request bodies at 10 MB without an error and sent the backend's address to the
     browser in `x-middleware-rewrite` (tried on 16.5.3). Nuxt's route uses h3 `proxyRequest`, which buffers bodies,
     and server rendering calls it in-process with the browser's cookies.
4. Compose: a monorepo's web service gets `http://backend:<port>` and waits for the backend; a web repo of a
   multi-repo project gets `http://host.docker.internal:8000` and the `host-gateway` mapping. With F11 "services
   only" nothing is set and the dev default `http://127.0.0.1:8000` applies.
5. Nothing on the API side changes, and no authentication or CSRF code is added: auth is planned separately.

## Options considered

- Credentialed CORS (runner-up): changes on both sides of every pack, third-party cookies when web and API are on
  different sites, a custom XSRF interceptor in Angular, and a wider API surface.
- An edge proxy only (Caddy in front): `make dev` and every deploy target would have to reproduce it.

## Consequences

- Cookies and same-origin rules work with no client code, in `make dev`, Compose and the image.
- nginx and the dev servers send the web app's Host, so the web domain must be in the backend's allowed hosts. The
  SSR packs' Node proxies send the backend's own host (`backend:8000`), so in production that name must be allowed
  too. Django's local settings allow any host.
- No proxy passes on an address or forwarding header the browser wrote (`X-Forwarded-For`, `X-Real-IP`,
  `Forwarded`, `X-Forwarded-Host`): a backend that limits or logs by address would take whatever the browser claims.
  The backend gets the peer's address: nginx's `$remote_addr` (behind a load balancer, set nginx's `set_real_ip_from`
  for it), SvelteKit's `getClientAddress()` (adapter-node's `ADDRESS_HEADER` and `XFF_DEPTH` behind one), and Nuxt's
  socket address. A Next.js route handler cannot see the address, so it sends none. Next.js and Nuxt pass a load
  balancer's `X-Forwarded-For` on only with `API_PROXY_TRUST_FORWARDED=true`. `X-Forwarded-Proto` passes when it is
  exactly `http` or `https`, else the proxy's own scheme: Django's production settings redirect a request they think
  came over http, so a proxy behind TLS termination must keep the load balancer's `https`.
- SvelteKit checks the Origin of form posts itself: over plain http behind a proxy, set `ORIGIN` (adapter-node).
- A backend behind a Host-routed platform (Cloud Run, Render, Fly) needs `Host $proxy_host` in nginx and the web
  origin in the backend's trusted origins; documented, not generated.
- Multi-repo Compose on Docker Engine for Linux: the backend publishes its port on 127.0.0.1 only, which containers
  cannot reach through `host-gateway`; run the web app with `make dev` there, or publish the port on the bridge.
- Mobile apps are not affected: they call the API's own address.
