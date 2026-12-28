# How should a generated web app reach its API: one origin through a proxy, or credentialed CORS?
Date: 2026-12-28   Needs: session cookies (Django `SessionAuthentication`, D7 "The framework's own auth (sessions or JWT)") and JWT in a cookie or a header must work; in `make dev` on the host, in Compose dev (multi-repo: API in another Compose project on the host; monorepo: `backend` service), and in the production image; for every web pack (React + Vite, Angular, Nuxt 4, Next.js 16, SvelteKit); CSRF stays on, no wildcard CORS; keeps working when web and API are deployed on different hosts. Issue #103, item 1.

## Options
| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| A. One origin: browser calls relative `/api/...`; dev server proxies `/api`; prod web server proxies `/api` to an upstream set at container start; CORS off | Every dev server has a proxy built in (Vite `server.proxy`, `preview.proxy` defaults to it; Angular `proxyConfig` feeds Vite's proxy). Browser sends cookies same-origin with no `credentials` option; Angular's XSRF interceptor only adds its header to relative / same-origin URLs, so A is the only option where it works out of the box. Django's CSRF Origin check passes when Origin = Host. nginx image renders `/etc/nginx/templates/*.template` with envsubst at start. | n/a (config) | yes, all first-party features |
| B. Credentialed CORS: API allows the web origin with `Access-Control-Allow-Credentials`, client sends `credentials: 'include'` / `withCredentials`, `CSRF_TRUSTED_ORIGINS` = web origin | Wildcard origin is forbidden with credentials (MDN). Needs work on both sides per pack (fetch option, Angular XSRF interceptor does not fire for absolute URLs, so a custom interceptor), plus `CORS_ALLOW_CREDENTIALS`, `CSRF_TRUSTED_ORIGINS`, and SameSite care: web and API on different *sites* (e.g. `app.vercel.app` + `api.fly.dev`) need `SameSite=None; Secure`, i.e. third-party cookies, which browsers restrict (MDN "Third-party cookies"). Contradicts "the API allows no other origin". | n/a | n/a |
| C. Edge proxy only (Caddy / Compose reverse proxy in front of both, routing `/api` to backend) | Same browser behaviour as A, but the routing lives outside the web image: every deploy target must reproduce it, and `make dev` without Compose has none. Good as an *addition* (the EC2 template already runs Caddy) but not on its own. | Caddy Apache-2.0 | yes |
| D. BFF: the SSR server (Nuxt/Next/SvelteKit) owns `/api/*` and forwards server-to-server | This *is* A for the three SSR packs: their Node server is the production web server, so the proxy is an app route reading an env var at runtime; no nginx. | n/a | yes |

## Findings
- Vite `server.proxy`: string shorthand sets `changeOrigin: true`; object form does not unless set. `preview.proxy` defaults to `server.proxy`, so `vite preview` (used by the e2e smoke test) gets the same proxy. Uses http-proxy-3. ([Vite server options](https://vite.dev/config/server-options#server-proxy), [Vite preview options](https://vite.dev/config/preview-options#preview-proxy), [vite/src/node/preview.ts](https://github.com/vitejs/vite/blob/main/packages/vite/src/node/preview.ts), [proxy middleware](https://github.com/vitejs/vite/blob/main/packages/vite/src/node/server/middlewares/proxy.ts), seen 2026-12-28)
- Angular CLI: `proxyConfig` on the `serve` target (`@angular/build:dev-server`); `/api/**` matches `/api` and below but not `/api-docs`; restart `ng serve` after edits. The dev-server loads the file with `loadProxyConfiguration` and hands it to Vite's `server.proxy`. A `proxy.conf.js` (module exporting the config) is the documented way to compute it in code. ([angular.dev/tools/cli/serve](https://angular.dev/tools/cli/serve), [angular-cli dev-server/vite/server.ts](https://github.com/angular/angular-cli/blob/main/packages/angular/build/src/builders/dev-server/vite/server.ts), [angular-cli wiki stories-proxy](https://github.com/angular/angular-cli/wiki/stories-proxy), seen 2026-12-28)
- Angular `HttpClient` XSRF: the interceptor reads a cookie and sets a header "on all mutating requests ... to relative and same origin URLs"; names set with `withXsrfConfiguration({cookieName, headerName})`. So with same origin, `withXsrfConfiguration({cookieName: 'csrftoken', headerName: 'X-CSRFToken'})` gives Django CSRF for free. ([angular.dev/best-practices/security](https://angular.dev/best-practices/security), [withXsrfConfiguration](https://angular.dev/api/common/http/withXsrfConfiguration), seen 2026-12-28)
- Nuxt: `routeRules: {'/x/**': {proxy: '...'}}` exists, but the target is written in `nuxt.config` (build). A server route can proxy at runtime with h3's `proxyRequest(event, url)`. `useFetch` with a relative URL during SSR uses `useRequestFetch`, which forwards the user's headers and cookies; headers are only forwarded to paths starting with `/`, never to absolute URLs. Runtime env overrides need the `NUXT_` prefix for `runtimeConfig`. ([Nuxt rendering / route rules](https://nuxt.com/docs/guide/concepts/rendering), [useRequestFetch](https://nuxt.com/docs/api/composables/use-request-fetch), [Nuxt data fetching: passing headers and cookies](https://nuxt.com/docs/getting-started/data-fetching), [Nuxt server imports](https://github.com/nuxt/nuxt/blob/main/docs/3.guide/6.going-further/5.server-imports.md), [Nuxt + Nitro runtime config](https://github.com/nuxt/nuxt/blob/main/docs/3.guide/7.nitro/index.md), seen 2026-12-28)
- Next.js: `rewrites()` in `next.config` is evaluated at **build** time and serialised into `routes-manifest.json`; `process.env` in a destination is the build value. External destinations are proxied by the running server. Next 16 renamed `middleware` to `proxy` (`proxy.ts`), runtime `nodejs` only; `NextResponse.rewrite(new URL(...))` proxies to another URL and reads env at request time. ([next.js load-custom-routes.ts](https://github.com/vercel/next.js/blob/canary/packages/next/src/lib/load-custom-routes.ts), [server-utils.ts](https://github.com/vercel/next.js/blob/canary/packages/next/src/server/server-utils.ts), [Upgrading to 16: middleware to proxy](https://nextjs.org/docs/app/guides/upgrading/version-16), [Backend for frontend guide](https://nextjs.org/docs/app/guides/backend-for-frontend), seen 2026-12-28)
- SvelteKit: `event.fetch` forwards `cookie` and `authorization` for same-origin requests; a relative `/api/...` is served by the app's own routes, so an `/api/[...path]` route is reached during SSR too. `handleFetch` can rewrite a URL to an internal address and add cookies. ([SvelteKit hooks: handleFetch](https://svelte.dev/docs/kit/hooks#Server-hooks-handleFetch), [SvelteKit load: cookies](https://svelte.dev/docs/kit/load#Cookies), seen 2026-12-28)
- nginx Docker image: templates in `/etc/nginx/templates/*.template` are rendered with envsubst to `NGINX_ENVSUBST_OUTPUT_DIR` (default `/etc/nginx/conf.d`), which "must be writable by the user running a container"; `NGINX_ENVSUBST_FILTER` limits which variables are substituted. Non-root needs `pid /tmp/...` and `*_temp_path /tmp/...` (our nginx.conf already does). ([docker-library/docs nginx README](https://github.com/docker-library/docs/blob/master/nginx/README.md), seen 2026-12-28)
- The entrypoint runs `/docker-entrypoint.d/*` only when the command's first word is `nginx` or `nginx-debug` (our `CMD ["nginx", "-g", "daemon off;"]` qualifies). `20-envsubst-on-templates.sh` checks `-w "$output_dir"` and only logs an error and skips if it is not writable; it does not create the output dir before the check. It substitutes only variables that exist in the environment; an unset `${VAR}` stays literal. It never touches a custom main `nginx.conf` (only the stream block case), so the main file must `include` the rendered output. ([docker-entrypoint.sh](https://github.com/nginx/docker-nginx/blob/master/entrypoint/docker-entrypoint.sh), [20-envsubst-on-templates.sh](https://github.com/nginx/docker-nginx/blob/master/entrypoint/20-envsubst-on-templates.sh), seen 2026-12-28)
- `15-local-resolvers.envsh`: when `NGINX_ENTRYPOINT_LOCAL_RESOLVERS` is set, exports `NGINX_LOCAL_RESOLVERS` from `/etc/resolv.conf` (IPv6 bracketed), available to templates. Works in Docker (127.0.0.11), ECS, Kubernetes alike. ([15-local-resolvers.envsh](https://github.com/nginx/docker-nginx/blob/master/entrypoint/15-local-resolvers.envsh), seen 2026-12-28)
- nginx `proxy_pass` "can contain variables. In this case, if an address is specified as a domain name, the name is searched among the described server groups, and, if not found, is determined using a resolver." Without a URI part the request URI is passed as sent. With a literal host (no variable) the name is resolved once at start and nginx refuses to start if it cannot. `upstream { server name resolve; }` re-resolves and is in open-source nginx since 1.27.3 (image is 1.30). ([ngx_http_proxy_module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass), [resolver](https://nginx.org/en/docs/http/ngx_http_core_module.html#resolver), [upstream server resolve](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#server), seen 2026-12-28)
- Compose: a container reaches the host with `extra_hosts: ["host.docker.internal:host-gateway"]` (needed on Linux; Docker Desktop has the name already). ([Networking in Compose: extra_hosts](https://docs.docker.com/compose/how-tos/networking/), seen 2026-12-28)
- Django CSRF: `CsrfViewMiddleware` verifies the Origin header against the current host and `CSRF_TRUSTED_ORIGINS`; for HTTPS with no Origin it does strict Referer checking. AJAX sends the token in `X-CSRFToken` read from the `csrftoken` cookie (when `CSRF_COOKIE_HTTPONLY` is False, the default). ([Django CSRF reference](https://docs.djangoproject.com/en/6.0/ref/csrf/), [How to use CSRF protection: AJAX](https://docs.djangoproject.com/en/6.0/howto/csrf/), seen 2026-12-28)
- Django settings: `CSRF_TRUSTED_ORIGINS` "For requests that include the Origin header, Django's CSRF protection requires that header match the origin present in the Host header"; `SESSION_COOKIE_SAMESITE` default `'Lax'`; `USE_X_FORWARDED_HOST` default False, only behind a proxy that sets it; `SECURE_PROXY_SSL_HEADER` needed for `is_secure()` behind a proxy (the pack's production settings already set it to `X-Forwarded-Proto`). ([Django settings](https://docs.djangoproject.com/en/6.0/ref/settings/), seen 2026-12-28)
- MDN CORS: credentialed requests need `Access-Control-Allow-Credentials: true` and the server must not answer with a wildcard origin; third-party cookie policies can still block the cookie. ([MDN CORS guide](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS), seen 2026-12-28)
- OWASP CSRF cheat sheet: prefer the framework's built-in CSRF defence; SameSite is defence in depth with limits; do not set cookies for a parent domain. ([OWASP CSRF Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html), seen 2026-12-28)
- In this repo today (read 2026-12-28): React/Angular images are `nginx:1.30-alpine` + `USER nginx` + custom `/etc/nginx/nginx.conf` (not nginx-unprivileged); Nuxt/Next/SvelteKit images are `node` servers; Django `CORS_ALLOWED_ORIGINS = env.list("CORS_ORIGINS", default=[])`, no `CSRF_TRUSTED_ORIGINS`, DRF `SessionAuthentication`; the EC2 Caddyfile serves `web` on the domain and `backend` on `api.<domain>` (two origins).

## Not verified
- Nuxt 4 ships h3 v1 with `proxyRequest` auto-imported in `server/`; the Nuxt docs page seen shows the Nitro v3 form (`import { defineHandler, proxyRequest } from 'nitro/h3'`). Check the pack's Nuxt/Nitro version before writing the route; the call is the same, the import differs.
- Next 16 `proxy.ts` + `NextResponse.rewrite` to an external URL: forwards body, cookies and `Set-Cookie` both ways? Seen documented for rewriting, not tested here with a session login and a streaming upload. A Route Handler `app/api/[...path]/route.ts` with `fetch(..., {duplex: 'half'})` is the fallback.
- SvelteKit: the pack uses a newer env API (`$app/env/public`, `src/env.ts`); I did not check how it declares a private runtime variable. The sketch writes `env.API_PROXY_TARGET` as a placeholder.
- Angular `proxy.conf.mjs` (ESM) vs `.js`/`.cjs` with the current `@angular/build`: the loader accepts JS modules (code seen), exact extensions not checked.
- Vite's http-proxy-3 forwarding `X-Forwarded-*` (`xfwd` option) and its default when unset.
- Whether Node's `localhost` resolves to `::1` first on the developer's machine; the sketch uses `127.0.0.1` to avoid it (runserver binds IPv4 by default).
- Not run: no generated project was started; every snippet below is unexecuted.

## Recommendation
**A (one origin), implemented per pack as: dev-server proxy for the two static SPAs plus an nginx `/api` proxy in their image; an `/api/[...path]` app route for the three SSR packs (D) that is the same in dev and production.** CORS stays off; credentialed CORS is not generated.

Deciding needs: it is the only option where session cookies *and* CSRF work with zero client code (no `credentials`, Angular XSRF works, Django's Origin=Host check passes), it matches "the API allows no other origin", it does not depend on third-party-cookie policy when API and web are on different sites, and the API host can change per environment with one runtime variable. JWT in a header passes through untouched; JWT in a cookie behaves like the session cookie.

Runner-up: **B (credentialed CORS)**. Lost because it needs changes on both sides of every pack, needs `SameSite=None` (third-party cookies) whenever web and API are on different sites, needs a custom XSRF interceptor in Angular, and widens the API's attack surface; keep it as a documented opt-in (`CORS_ORIGINS` already exists) for third-party browser clients. **C (edge proxy)** is complementary, not a replacement: keep Caddy, but route only to `web`.

---

## Implementation sketch

### One variable name
Propose a single name everywhere, **`API_PROXY_TARGET`** = the API's origin, scheme + host + port, **no path, no trailing slash** (e.g. `http://127.0.0.1:8000`, `http://backend:8000`, `https://api.example.com`). It is read by the dev servers, by the Node SSR servers at runtime, and by the nginx template at container start. (The issue suggested `API_PROXY_TARGET` for dev and `API_UPSTREAM` for nginx; one name means one line in `.env.example`, Compose, `app.env` and the deploy docs, and the value has the same meaning in all of them.) It is **never** public: drop `VITE_API_URL`, `NEXT_PUBLIC_API_URL`, `NUXT_PUBLIC_API_URL`, `PUBLIC_API_URL`, `environment.apiUrl`; the browser base becomes `''` (relative). Default when unset: `http://127.0.0.1:8000` in dev configs; the nginx image has no default (see below).

### React + Vite (`stack-packs/react-vite`)
- `files/vite.config.ts.tmpl`, add to `defineConfig` (`preview.proxy` inherits it, so `vite preview` and the e2e smoke test get it too):
  ```ts
  const apiProxyTarget = process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000'
  // ...
  server: { proxy: { '/api': { target: apiProxyTarget, changeOrigin: false, xfwd: true } } },
  ```
  `changeOrigin: false` keeps `Host: localhost:5173`, so Django sees Origin = Host (CSRF passes) and `localhost` is already in `ALLOWED_HOSTS`.
- `files/src/lib/api.ts`: `export const API_URL = ''` (or remove the base); keep `/api/v1/...` paths. Add CSRF for unsafe methods: read `csrftoken` from `document.cookie` and set `X-CSRFToken` when the method is not GET/HEAD/OPTIONS. `fetch` defaults to `credentials: 'same-origin'`, nothing else to add. Update `api.test.ts` (`API_URL` is `''`).
- `files/.env.example`, docs: replace `VITE_API_URL` with `API_PROXY_TARGET` (read by `vite`, not built into files).
- Image: see "nginx (React + Angular images)".

### Angular (`stack-packs/angular`)
- New `files/proxy.conf.mjs` (or `.js`):
  ```js
  // ng serve proxies /api to the backend, so the browser stays on one origin (cookies + XSRF work).
  export default {
    '/api/**': { target: process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000', secure: true, changeOrigin: false, xfwd: true },
  };
  ```
- `angular.json` (wherever the pack writes it): `projects.<app>.architect.serve.options.proxyConfig: "proxy.conf.mjs"`.
- `src/environments/environment.ts`: drop `apiUrl` (or set `''`); `core/api.ts` `API_URL` token factory returns `''`.
- `app.config.ts`: `provideHttpClient(withFetch(), withXsrfConfiguration({ cookieName: 'csrftoken', headerName: 'X-CSRFToken' }))` — only works because URLs are relative.
- Image: see nginx below; Dockerfile comment "The backend's address is built in" goes.

### nginx (React + Angular images)
- New `files/nginx/api.conf.template` (copied to `/etc/nginx/templates/api.conf.template`):
  ```nginx
  # Rendered at container start by the nginx image (envsubst) to /tmp/api.conf. API_PROXY_TARGET: origin, no path.
  resolver ${NGINX_LOCAL_RESOLVERS} valid=30s ipv6=off;
  location /api/ {
    set $api_upstream ${API_PROXY_TARGET};   # a variable: resolved per request, so nginx starts even if the API is down
    proxy_pass $api_upstream;                # no URI part: /api/... is passed as sent
    proxy_http_version 1.1;
    proxy_set_header Host $host;             # Django: Origin = Host, so CSRF passes; add the domain to DJANGO_ALLOWED_HOSTS
    proxy_set_header X-Forwarded-Proto $forwarded_proto;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_ssl_server_name on;                # https upstream on another host: send SNI
  }
  ```
- `files/nginx.conf` (http block): `map $http_x_forwarded_proto $forwarded_proto { default $http_x_forwarded_proto; "" $scheme; }` (keeps Caddy/ALB's `https`, so Django's `SECURE_SSL_REDIRECT` does not loop; plain `http` when the image is hit directly). In `server {}`: `include /tmp/api.conf;` before `location /`.
- `Dockerfile.tmpl` (nginx stage):
  ```dockerfile
  COPY nginx/api.conf.template /etc/nginx/templates/api.conf.template
  # The image renders templates at start; /tmp is the only place the nginx user can write.
  ENV NGINX_ENVSUBST_OUTPUT_DIR=/tmp \
      NGINX_ENVSUBST_FILTER='^(API_PROXY_TARGET|NGINX_LOCAL_RESOLVERS)$' \
      NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
  ```
  Keep `CMD ["nginx", ...]` (the entrypoint only runs templates when the command starts with `nginx`). `/tmp` must be used directly, not `/tmp/nginx`: the script checks writability before `mkdir`, and `/tmp` may be a fresh tmpfs. The filter stops envsubst from touching anything but the two names (nginx's own `$host`, `$uri` are safe anyway, but the filter makes it explicit).
- Unset `API_PROXY_TARGET`: envsubst leaves `${API_PROXY_TARGET}` literal and `nginx -t` fails at start. Prefer that loud failure over a silent default; the healthcheck reports it. (Alternative: `ENV API_PROXY_TARGET=http://backend:8000`, right for monorepo + EC2, wrong elsewhere.)
- The `/healthz` location stays static (no upstream), so liveness does not depend on the API.

### Nuxt 4 (`stack-packs/nuxt`)
- New `files/server/api/[...path].ts` (Nitro serves it under `/api/**` in `nuxt dev` and in `.output/server`):
  ```ts
  // Same origin for the browser: /api/** goes to the backend. API_PROXY_TARGET is read at runtime.
  export default defineEventHandler((event) => {
    const target = (process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000').replace(/\/+$/, '')
    return proxyRequest(event, target + event.path)   // event.path keeps /api/... and the query
  })
  ```
  (h3 v1 auto-import; Nitro v3 form imports from `nitro/h3`, see Not verified.) Using `process.env` directly keeps the one name; the runtimeConfig route would need `NUXT_API_PROXY_TARGET`.
- `nuxt.config.ts.tmpl`: drop `runtimeConfig.public.apiUrl`. `composables/useApi.ts` + `utils/api.ts`: base `''`. In pages use `useFetch('/api/v1/...')`: on the server it calls the route above internally and forwards the browser's cookies (`useRequestFetch`); in the browser it is same-origin. Add `X-CSRFToken` from `useCookie('csrftoken')` on unsafe methods.
- `Dockerfile.tmpl`: comment `NUXT_PUBLIC_API_URL` → `API_PROXY_TARGET` (read when the server starts).

### Next.js 16 (`stack-packs/nextjs`)
- Do **not** use `rewrites()` (destination frozen at build). New `files/proxy.ts`:
  ```ts
  import { type NextRequest, NextResponse } from 'next/server'
  // Same origin for the browser: /api/** is proxied to the backend. Read at request time (nodejs runtime).
  export function proxy(request: NextRequest) {
    const target = (process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000').replace(/\/+$/, '')
    return NextResponse.rewrite(new URL(request.nextUrl.pathname + request.nextUrl.search, target))
  }
  export const config = { matcher: '/api/:path*' }
  ```
  Fallback if rewrite misbehaves with bodies or `Set-Cookie`: `app/api/[...path]/route.ts` exporting GET/POST/PUT/PATCH/DELETE that `fetch(target + path, { method, headers, body: request.body, duplex: 'half', redirect: 'manual' })`.
- `lib/api.ts`: browser base `''`. Server components / route handlers / server actions need an absolute URL: add `lib/server-api.ts` (`import 'server-only'`) with base `process.env.API_PROXY_TARGET` that forwards `(await cookies()).toString()` as `Cookie` and, for unsafe methods, `X-CSRFToken` from the `csrftoken` cookie. Never `NEXT_PUBLIC_*`.
- `.env.example`, docs, Dockerfile comment: `API_PROXY_TARGET` (runtime, server only).

### SvelteKit (`stack-packs/sveltekit`)
- New `files/src/routes/api/[...path]/+server.ts`:
  ```ts
  import type { RequestHandler } from './$types'
  // Same origin for the browser: /api/** goes to the backend. Runs in `vite dev` and in the Node build alike.
  export const fallback: RequestHandler = ({ request, url }) => {
    const target = (env.API_PROXY_TARGET || 'http://127.0.0.1:8000').replace(/\/+$/, '')   // private, runtime
    return fetch(new Request(target + url.pathname + url.search, request))  // keeps method, headers, cookies, body
  }
  ```
  (`env` = the pack's private runtime env; see Not verified. A body stream may need `duplex: 'half'`.) No Vite proxy needed: the route serves dev too, and `load`'s `fetch('/api/...')` reaches it during SSR with the user's cookies.
- `src/env.ts`: replace public `PUBLIC_API_URL` with private `API_PROXY_TARGET`. `lib/api.ts` base `''`. Add `X-CSRFToken` on unsafe methods.

### Compose (`skills/bootstrap/scripts/run_local.py`, web service)
| Layout | `API_PROXY_TARGET` in the web service | Extra |
|---|---|---|
| Monorepo (backend in the same compose) | `http://backend:8000` | `depends_on: backend: condition: service_healthy` |
| Multi-repo (backend in its own compose, port 8000 published on the host) | `http://host.docker.internal:8000` | `extra_hosts: ["host.docker.internal:host-gateway"]` (needed on Linux) |
| F11 "services only" (`make dev` on the host) | nothing; default `http://127.0.0.1:8000` | — |
The browser always opens the web port only (5173/4200/3000). The backend container's runserver binds `0.0.0.0:8000` already, so `host.docker.internal` reaches it.

### Production / deploy
- Set `API_PROXY_TARGET` in the web app's runtime env (`app.env` on EC2): `http://backend:8000` when both run in one compose (EC2 template), or `https://api.example.com` when the API is elsewhere (the nginx `resolver` + `proxy_ssl_server_name` cover it; SSR packs just `fetch`).
- Caddy (EC2): route the domain to `web` only; `api.<domain>` may stay for mobile clients and the API docs, but the web app no longer needs it.
- API on another host *behind a Host-routed platform* (Cloud Run, Render, Fly): `proxy_set_header Host $host` would mis-route. Then send the upstream's host (`proxy_set_header Host $proxy_host`, `X-Forwarded-Host $host`) and set `CSRF_TRUSTED_ORIGINS=https://www.example.com` on the API. Document this as the one known variant; do not generate it.

### API side (Django; same rules for the other backends)
- Must: add `DJANGO_ALLOWED_HOSTS` += the **web** domain (requests arrive with the web Host). Keep `SECURE_PROXY_SSL_HEADER` (already set). Add `CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])` to base settings, empty by default (needed only for the Host-routed variant above). Keep `CSRF_COOKIE_HTTPONLY = False` (default) so the clients can read `csrftoken`; give the SPA a way to get the cookie (e.g. a `GET /api/v1/auth/csrf` view with `@ensure_csrf_cookie`, or the login endpoint sets it).
- Must not: set `CORS_ALLOW_CREDENTIALS`, `CORS_ALLOW_ALL_ORIGINS`, or a wildcard; leave `CORS_ORIGINS` empty (CORS off, "the API allows no other origin"); change `SESSION_COOKIE_SAMESITE` / `CSRF_COOKIE_SAMESITE` from `Lax`; set `SESSION_COOKIE_DOMAIN` to a parent domain (OWASP); enable `USE_X_FORWARDED_HOST` by default.
- JWT: header tokens pass through the proxy unchanged; cookie tokens behave like the session cookie (HttpOnly, Secure, SameSite=Lax) and still need CSRF on unsafe methods.

### Tests to add (generator level)
- Each web pack's golden output contains the proxy (vite.config / proxy.conf / server route / proxy.ts) and no `*_API_URL` public variable.
- nginx image: `docker run -e API_PROXY_TARGET=http://example.invalid:1 <image>` starts, `/healthz` is 200, `/api/x` is 502 (resolver path works, no start failure); without the variable, start fails.
- Compose: multi-repo web service has `extra_hosts` + `host.docker.internal`; monorepo has `backend`.
- Django golden: `CSRF_TRUSTED_ORIGINS` present and empty; `CORS_ALLOW_CREDENTIALS` absent.
