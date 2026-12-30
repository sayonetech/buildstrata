# Stack conventions

Paths are relative to this project's folder.

## Commands

Run them in this folder.

- `pnpm install`: install dependencies.
- `pnpm run dev`: run the app with live reload on port 3000.
- `pnpm exec vitest run`: unit tests (Vitest).
- `pnpm run lint`: lint (ESLint).
- `pnpm exec prettier --write --no-error-on-unmatched-pattern app components lib hooks store tests e2e next.config.ts playwright.config.ts vitest.config.mts eslint.config.mjs`: format (Prettier).
- `pnpm exec tsc --noEmit`: type check.
- `pnpm run build`: production build.
- `pnpm exec playwright test`: end-to-end smoke test (Playwright) against the production build.

## Settings

- `API_PROXY_TARGET`: the backend's origin (scheme, host and port, no path), `http://127.0.0.1:8000` when unset.
  Server only, read on every request, so one build runs against any backend: set it where the app runs, not at
  build time. Next.js writes every `NEXT_PUBLIC_*` value into the browser bundle at build time: never put a secret
  or the backend's address in one.
- Next.js reads `.env` itself in development. Tests do not read it.

## Layout

- `app/`: routes (App Router). `app/<name>/route.ts` is a route handler; `app/healthz/route.ts` is the health check.
- `app/api/[...path]/route.ts`: forwards every `/api/...` request, cookies and body included, to `API_PROXY_TARGET`
  and streams the answer back, so the browser and the API share one origin (no CORS). Keep app routes out of
  `app/api/`. Next.js redirects a path ending in `/` to the one without it, so API routes take no trailing slash.
  The backend sees its own host name; the browser's host and scheme arrive in `X-Forwarded-Host` and
  `X-Forwarded-Proto`, as from every web pack. A backend that checks the origin of a signed-in request (Django's
  CSRF check) needs this app's origin in its trusted origins.
- `lib/api.ts`: the one way to call the backend: `api<T>(path, init)`. It sends and reads JSON and throws
  `ApiError` with the backend's problem+json body on an error. In the browser it calls the relative `/api/...`;
  code on the server (server components, route handlers) passes an absolute base as the third argument.
- `app/providers.tsx`, `lib/query-client.ts`: TanStack Query. Fetch server data with `useQuery` around `api()`;
  keep client-only state in a Zustand store under `store/`, made per request through context when a server
  component needs it.
- `components/ui/`: shadcn/ui components, copied in by its CLI (`pnpm dlx shadcn@4.24.1 add <component>`). They are
  this project's code now; edit them freely. `components.json` tells the CLI where things go.
- `tests/*.test.ts(x)`: Vitest tests. A component test starts with `// @vitest-environment jsdom`.
- `e2e/`: Playwright tests.
- `next.config.ts`: keep `output: "standalone"`, which the Docker image needs, and the `turbopack` rules, which load
  Tailwind.

## Health check

`GET /healthz` on port 3000 returns `{"status": "ok"}`. Docker calls it; change both together.

## Rules

- Run `pnpm exec prettier --write --no-error-on-unmatched-pattern app components lib hooks store tests e2e next.config.ts playwright.config.ts vitest.config.mts eslint.config.mjs`, `pnpm run lint` and `pnpm exec tsc --noEmit` before a pull request.
- Call the backend only through `lib/api.ts`.
- Add a dependency with `pnpm add --save-exact` and commit `pnpm-lock.yaml`.

## Not built yet (TODO)

Chosen in `project-profile.yaml`, not in the starter yet:

- TODO: no security headers are sent yet (G7: Security headers (CSP, HSTS...)): add Strict-Transport-Security, X-Content-Type-Options, Referrer-Policy, X-Frame-Options and a Content-Security-Policy with `async headers()` in `next.config.ts`. The policy depends on the UI kit, the fonts and where the API is: start it as `Content-Security-Policy-Report-Only`.
