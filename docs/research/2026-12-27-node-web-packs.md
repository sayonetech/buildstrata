# Four more Node packs: Fastify (D2 "Express / Fastify"), Nuxt, Angular and SvelteKit

Date: 2026-12-27   Needs: (1) one pack per questionnaire option that #22 puts next in line by usage: D2 "Express / Fastify", C2 "Vue / Nuxt", C2 "Angular", C2 "SvelteKit" (option text from `data/questionnaire.yaml`); (2) each pack meets the bar of the packs we have (`stack-packs/README.md`, ADR 0009): an official generator pinned to an exact version, every package pinned exactly, run with no prompt and no TTY, and a smoke test that installs, tests, checks coverage, lints, checks formatting, type checks, builds, runs end-to-end tests where the web packs have them, starts the dev server and calls the health route; (3) the backend pack serves the same contract as the other backends (`/healthz`, `/readyz`, `/api/v1`, OpenAPI 3.1 at `/api/v1/schema` with Scalar at `/api/v1/docs`, RFC 9457 errors with `code` and `request_id`, `X-Request-Id`, JSON logs, CORS from the environment, Sentry only when `SENTRY_DSN` is set); (4) the web packs call the backend at `http://localhost:8000` by default through the framework's own public setting.

How this was checked: npm registry metadata (`npm view <pkg> version time license peerDependencies engines`), the generators' own output, image digests with `docker buildx imagetools inspect`, and real runs of `tests/stackpacks/smoke.py <pack>` on macOS with Node 26.15.0 and pnpm 12.30.1. All seen 2026-12-27.

## D2 "Express / Fastify": the pack generates Fastify

One D2 option names two frameworks; a pack generates one. Usage, from the Stack Overflow Developer Survey 2026 ("used in the past year", published 2026-10-06, [data page](https://survey.stackoverflow.co/2026/technology/data), seen 2026-12-25 for #22) and npm downloads (November 2025 to November 2026, pulled for #22 on 2026-12-25):

| | Survey 2026 | Trend | npm, 2026-12-27 |
|---|---|---|---|
| Express | 15.6% | Falling, −4.3 points | `express` 5.3.0 (`latest-4` 4.22.3), MIT |
| Fastify | 3.5% | Gaining share: downloads grew 2.6× faster than npm as a whole | `fastify` 5.12.10 (2026-12-15), MIT; 6.0.0-rc.0 on `next` |

Express is used far more today. The pack still generates **Fastify**, because the backend contract above is mostly built into Fastify and its official plugins, while Express needs a third-party package for nearly every line of it:

| Contract item | Fastify 5 | Express 5 |
|---|---|---|
| JSON logs, levels, redaction | built in (pino) | add pino-http or morgan |
| Request id in and out | `genReqId` + `requestIdHeader`, logged on every line | add a middleware |
| Request and response validation | JSON Schema built in; TypeBox types via `@fastify/type-provider-typebox` | add zod/celebrate/express-validator |
| OpenAPI 3.1 from the routes | `@fastify/swagger` (official) | hand-written spec or a third-party generator |
| Scalar at `/api/v1/docs` | `@scalar/fastify-api-reference` (from Scalar) | `@scalar/express-api-reference` |
| CORS, security headers, rate limit | `@fastify/cors`, `@fastify/helmet`, `@fastify/rate-limit` (official) | `cors`, `helmet`, `express-rate-limit` (third party) |
| Tests without a port | `app.inject()` built in | add supertest |
| Sentry | `Sentry.setupFastifyErrorHandler` | `Sentry.setupExpressErrorHandler` |

Fewer dependencies to pin and update, one maintainer group for most of them, and a contract that is checked by schemas rather than by hand. Fastify is also the faster-growing of the two, so the choice should age well. The cost: Express users get a pack in a framework they may not know; its routing and plugin model differ. The pack folder is `stack-packs/fastify` (its `id` is `fastify`), and its `matches` is the option text `Express / Fastify`. If demand shows up for Express itself, a second pack can match the same option only after D2 is split into two options (one pack per option today).

Fastify 6 is a release candidate only, so the pack stays on 5.12.10.

## Pins (npm, 2026-12-27)

pnpm 12.30.1 refuses a version published less than a day earlier (`minimumReleaseAge`): `typebox` 1.4.13 came out that morning, so the pack pins 1.4.12.

| Pack | Generator | Packages, exact versions |
|---|---|---|
| fastify | `fastify-cli` 8.0.4 (2026-11-26), `generate --lang=ts --esm`; the pack then replaces its scripts and dependencies | `fastify` 5.12.10, `@fastify/cors` 11.4.3, `@fastify/helmet` 13.2.1, `@fastify/rate-limit` 11.3.1, `@fastify/swagger` 9.10.0, `@fastify/type-provider-typebox` 6.3.1, `@scalar/fastify-api-reference` 1.89.0, `typebox` 1.4.12; dev: `typescript` 7.1.2 (2026-12-17), `@types/node` 22.20.8, `vitest` and `@vitest/coverage-v8` 5.1.2, `oxlint` 1.99.0, `prettier` 3.10.3, `pino-pretty` 13.2.0; by answer: `pg` 8.23.1 + `@types/pg` 8.23.1 (D3 PostgreSQL), `mysql2` 3.27.0 (MySQL), `ioredis` 6.2.0 (D5 Redis / Valkey), `@sentry/node` 11.29.0 (F8 Sentry) |
| sveltekit | `sv` 1.12.1 (2026-12-21), `create --template minimal --types ts --add prettier eslint sveltekit-adapter=adapter:node` | `@sveltejs/kit` 3.7.0 (2026-12-22), `@sveltejs/adapter-node` 6.0.8, `@sveltejs/vite-plugin-svelte` 7.4.0, `svelte` 5.63.0, `svelte-check` 4.8.2, `vite` 8.4.6, `typescript` 6.0.3, `eslint` 10.17.0, `@eslint/js` 10.0.1, `typescript-eslint` 8.77.0, `eslint-plugin-svelte` 3.24.1, `eslint-config-prettier` 10.2.0, `globals` 17.15.1, `prettier` 3.10.3, `prettier-plugin-svelte` 4.2.0, `vitest` 5.1.2, `@vitest/coverage-v8` 5.1.2, `@playwright/test` 1.66.1, `@types/node` 22.20.8 |
| nuxt | `create-nuxt` 4.2.0 (2026-12-15), `--template minimal --no-modules`; it downloads the template from the `v4` branch of nuxt/starter (commit 8ab4b39, 2026-12-02), so the pins, not the template's ranges, decide the versions | `nuxt` 4.7.1 (2026-11-30), `vue` 3.5.48, `vue-router` 5.7.7; dev: `@nuxt/eslint` 1.17.0, `eslint` 10.17.0, `@nuxt/test-utils` 4.5.0, `@vue/test-utils` 2.6.0, `happy-dom` 21.0.4, `vitest` 5.1.2, `@vitest/coverage-v8` 5.1.2, `@playwright/test` 1.66.1, `prettier` 3.10.3, `typescript` 6.0.3, `vue-tsc` 3.4.5, `@types/node` 22.20.8 |
| angular | `@angular/cli` 22.3.2 (2026-12-16), `new app --directory <repo> --ssr false --zoneless true --test-runner vitest --ai-config none` | `@angular/common`, `compiler`, `core`, `forms`, `platform-browser`, `router` 22.3.4 (2026-12-17), `rxjs` 7.8.2, `tslib` 2.9.1; dev: `@angular/build` 22.3.2, `@angular/cli` 22.3.2, `@angular/compiler-cli` 22.3.4, `typescript` 6.0.3, `vitest` 5.1.2, `@vitest/coverage-v8` 5.1.2, `jsdom` 31.3.0, `prettier` 3.10.3, `@playwright/test` 1.66.1, `eslint` 10.17.0, `@eslint/js` 10.0.1, `typescript-eslint` 8.77.0, `angular-eslint` 22.9.0 (2026-12-22) |
| web packs, C4 = Tailwind only | — | `tailwindcss` 4.3.5; `@tailwindcss/vite` 4.3.5 (SvelteKit, Nuxt) or `@tailwindcss/postcss` 4.3.5 (Angular, whose build reads `.postcssrc.json`) |

All of the above are MIT, except `typescript` (Apache-2.0) and `happy-dom` (MIT). TypeScript 7.1.2 is the current `latest`, but Nuxt's `vue-tsc` and `svelte-check` need the compiler API that TypeScript 7 does not ship, and `@angular/compiler-cli` 22.3.4 asks for `typescript >=6.0 <6.1`. So the three web packs pin 6.0.3 (2026-04-16); Fastify, which only runs `tsc`, uses 7.1.2.

Node: `nuxt` 4.7.1 needs `^22.22.3 || ^24.15.0 || >=26.0.0`, the same floor as the other Node packs (`[22.22.3, 24.15.0]`).

Images (digests from `docker buildx imagetools inspect`, 2026-12-27): build and Node runtime stage `node:22-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e`; `make up` dev container `node:24-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202`; Angular's runtime stage `nginx:1.30-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce` (the one react-vite uses).

## Decisions per pack

- **Ports.** Fastify 8000 (every backend), Nuxt 3000 (its default), Angular 4200 (its default), SvelteKit 5173 (Vite's default, like react-vite).
- **Public settings.** SvelteKit: `PUBLIC_API_URL`, declared in `src/env.ts` with `defineEnvVars` and read from `$app/env/public` (Kit 3's replacement for `$env/dynamic/public`); read when the server starts. Nuxt: `runtimeConfig.public.apiUrl`, set by `NUXT_PUBLIC_API_URL` when the server starts. Angular has no runtime setting: `src/environments/environment.ts`, built into the bundle; another environment means another file and a `fileReplacements` entry.
- **Health in the web apps.** SvelteKit: a `+server.ts` route. Nuxt: `server/routes/healthz.ts`. Angular's dev server cannot run code, so `public/healthz` holds the JSON in development and an nginx rule answers in the image.
- **Images.** SvelteKit and Nuxt build a Node server (adapter-node, Nitro) and run it as the `node` user; Angular's static build is served by nginx as the `nginx` user, like react-vite.
- **Unit tests.** SvelteKit: Vitest in Node. Nuxt: Vitest inside a Nuxt app (`@nuxt/test-utils`, happy-dom), so composables and pages are tested with the real runtime config. Angular: `ng test`, which runs Vitest (Angular 22's default runner) with jsdom.
- **Type checks.** SvelteKit `svelte-check`; Nuxt `nuxt typecheck` (vue-tsc); Angular `ngc -p tsconfig.app.json --noEmit`, which also checks the templates.
- **Lint.** SvelteKit and Angular: ESLint with typescript-eslint and the framework plugin (`eslint-plugin-svelte`, `angular-eslint`); Nuxt: the `@nuxt/eslint` module; Fastify: oxlint, like nestjs and react-vite.
- **pnpm 12 permissions.** `vue-router` 5.7 offers agent skills, which pnpm 12 asks to approve. The Nuxt pack denies them in `pnpm-workspace.yaml` (`permissions: vue-router: skills: false`), so an install installs none.

## Open points

- `create-nuxt` downloads the head of the nuxt/starter `v4` branch, so the generator's output can change without a version change. The pack overrides the files that matter (`app/app.vue`, `nuxt.config.ts`, `.gitignore`) and pins every package; a template change can still add or remove a file.
- Angular builds `apiUrl` into the bundle, so one image serves one environment. A runtime `config.json` would lift that, at the cost of an extra request before the app starts.
- The smoke runs used Node 26.15.0 (the local Node 22 is older than the floor); CI runs them on 22.22.3.
