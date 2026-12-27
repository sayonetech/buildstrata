# What the web packs add from the web answers, and what a mobile pack needs

Date: 2026-12-27   Needs: (1) each answer to B3, C3, C4, C5, C7, C10 (and the separate web builds an accepted architecture can ask for) changes the generated web app, or leaves a README TODO that says why not; (2) every package and generator pinned to an exact version (ADR 0009, ADR 0017), run without a prompt and without a TTY; (3) nothing vendored: generators and component code come from upstream at run time; (4) the result builds (`pnpm run build`) and passes the pack's lint and test commands; (5) works in a single web repo and in an `apps` repo (`apps/web/`, `apps/mobile/`); (6) the react-vite image (nginx) sends the usual security headers without breaking the app; (7) enough facts to write a mobile stack pack for E2 = Flutter and E2 = React Native (Expo), with E12 = Fastlane + GitHub Actions.

Found in the group 1 review: shadcn/ui, Tailwind, TanStack Query, Zustand, a pnpm workspace, the sitemap/robots/Open Graph files and the prototype named by C7 are all asked for but none is generated, and an accepted ADR asked for separate patient and staff web builds while only one `apps/web/` exists.

Question ids checked against `data/questionnaire.yaml` on 2026-12-27: the web section has C1 to C7, C9 and C10. **There is no C8, C11 or C12, and no question for "several web builds".** Separate builds come only from the architecture (B1/B10 and its ADR), so the generator has nothing to read them from today (see section 5).

How this was checked: npm registry metadata (`npm view <pkg> version license time.modified`), the official docs pages listed below, and real runs in an empty scratch folder with stdin from `/dev/null` (no TTY): macOS, Node 22.17.1, pnpm 10.24.0 (the packs pin pnpm 12.30.1; the runs used the local pnpm), Flutter 3.50.1, git. All sources seen 2026-12-27.

## Options

### C4 UI / styling and C5 state & data fetching (versions from npm, 2026-12-27)

| Option (C4 / C5 text) | Packages, exact current version | Licence | Maintained? |
|---|---|---|---|
| shadcn/ui + Tailwind | `shadcn` CLI 4.24.1 (2026-12-04); `tailwindcss` 4.3.5, `@tailwindcss/vite` 4.3.5 (2026-12-09). The CLI adds `class-variance-authority` 0.7.1, `cn` 0.5.2, `lucide-react` 1.96.0, `radix-ui` 1.10.1, `tw-animate-css` 1.5.0, `shadcn` (for `shadcn/tailwind.css`), and on Vite `@fontsource-variable/geist` 6.0.1 | MIT (shadcn, tailwind, cn, radix-ui, tw-animate-css), Apache-2.0 (class-variance-authority), ISC (lucide-react) | Yes; component code is copied into the project by the CLI from the upstream registry, so the client owns it |
| MUI | `@mui/material` 9.6.0, `@emotion/react` 11.14.0, `@emotion/styled` 11.14.1; Next.js also `@mui/material-nextjs` 9.6.0 + `@emotion/cache` | MIT | Yes (2026-11-23) |
| Ant Design | `antd` 6.7.5 (2026-12-24); Next.js also `@ant-design/nextjs-registry` 1.3.0 | MIT | Yes |
| Chakra UI | `@chakra-ui/react` 3.38.0 (2026-12-26), `@emotion/react` 11.14.0; snippets from `@chakra-ui/cli` 3.38.0 (adds `next-themes` 0.4.6, `react-icons` 5.7.0) | MIT | Yes |
| Tailwind only | `tailwindcss` 4.3.5 + `@tailwindcss/vite` 4.3.5 (Vite). `create-next-app@16.5.3 --tailwind` already installs `tailwindcss` 4.3.3 + `@tailwindcss/turbopack` 4.3.3 | MIT | Yes |
| Custom design system | Nothing to install; Buildstrata cannot know it | — | — |
| TanStack Query + Zustand | `@tanstack/react-query` 5.108.11 (2026-12-27), `@tanstack/react-query-devtools` 5.108.11, `@tanstack/eslint-plugin-query` 5.108.11, `zustand` 5.1.1 (2026-12-22) | MIT | Yes |
| Redux Toolkit (+ RTK Query) | `@reduxjs/toolkit` 2.17.0 (RTK Query is inside it), `react-redux` 9.3.3 | MIT | Yes |
| React Context only | Nothing to install | — | — |

### B3 monorepo tooling (only the JS side)

| Option | Facts | Licence |
|---|---|---|
| pnpm workspaces | `pnpm-workspace.yaml` at the root with `packages:`; one shared `pnpm-lock.yaml` by default | MIT |
| Turborepo | `turbo` 2.11.17. "turbo is built on top of Workspaces, a feature of package managers": it needs the same `pnpm-workspace.yaml`, plus `turbo.json` | MIT |
| Nx | `nx` 24.2.1 | MIT |
| Melos (Flutter) | Dart only; not part of this note | — |

### Mobile (E2, E12)

| Option | Generator, exact version | Licence | Maintained? |
|---|---|---|---|
| React Native (Expo) | `create-expo-app` 5.0.0 (2026-12-10) creates Expo SDK `expo` ~58.1.5, `react-native` 0.88.2, `react` 19.3.0, `expo-router` ~58.1.2, TypeScript ~6.0.3. Tests: `jest-expo` 58.0.18, `jest` 30.5.2, `@testing-library/react-native` 14.1.1. Lint: `eslint-config-expo` 58.0.4 | BSD-3-Clause (create-expo-app), MIT (expo, template LICENSE "650 Industries") | Yes |
| Flutter | Flutter 3.50.4 stable (released 2026-12-21, Dart 3.14.4); `flutter create`. Lints: `flutter_lints` ^6.0.0 (6.0.0, 2025-05-27) | BSD-3-Clause | Yes |
| E12 Fastlane + GitHub Actions | `fastlane` 2.243.0 (2026-12-11), needs Ruby >= 3.3.0 | MIT | Yes |

## Findings

### 1. UI kit, styling, data fetching, state

- **Tailwind v4 on Vite** is two packages and two edits: `pnpm add tailwindcss @tailwindcss/vite`, add `tailwindcss()` to `plugins` in `vite.config.ts`, and put `@import "tailwindcss";` in the CSS entry. No `tailwind.config.js` and no PostCSS file ([tailwindcss.com/docs/installation/using-vite](https://tailwindcss.com/docs/installation/using-vite), seen 2026-12-27).
- **Tailwind on Next.js 16.5.3**: `create-next-app --tailwind` (already in the nextjs pack) writes no `postcss.config.*`. It adds `@tailwindcss/turbopack` 4.3.3 and a `turbopack.rules["*.css"].loaders: ["@tailwindcss/turbopack"]` entry in `next.config.ts` (real run, 2026-12-27). The pack's `next.config.ts.tmpl` must keep that block, or Tailwind stops working.
- **shadcn CLI 4.24.1 flags** (`npx shadcn@4.24.1 init --help`, run 2026-12-27): `-t/--template` (next, start, vite, react-router, laravel, astro), `-b/--base` (base, radix, aria, ui-sdk), `-p/--preset`, `--monorepo/--no-monorepo`, `-y/--yes` (default true), `-d/--defaults` (= `--template=next --preset=base-nova`), `-c/--cwd`, `--css-variables` (default), `--no-rtl`. `init` and `create` are the same command. The docs show `pnpm dlx shadcn@latest init -t vite` and `init -t vite --monorepo` ([ui.shadcn.com/docs/installation/vite](https://ui.shadcn.com/docs/installation/vite), [ui.shadcn.com/docs/cli](https://ui.shadcn.com/docs/cli), seen 2026-12-27).
- **Real run, Vite** (create-vite 9.4.2 react-ts, then Tailwind as above, then the `@/*` alias): `npx --yes shadcn@4.24.1 init --template vite --base radix --preset nova --no-monorepo --yes </dev/null` exited 0 in about 10 s, no prompt. It wrote `components.json` (`"style": "radix-nova"`, `"rsc": false`, `"tailwind.css": "src/index.css"`, `"baseColor": "neutral"`, `"iconLibrary": "lucide"`), `src/components/ui/button.tsx`, `src/lib/utils.ts` (one line: `export { cn } from "cn"`), and 129 lines of theme variables in `src/index.css`. It **installs packages itself** (no flag to stop it) and saves them with `^` ranges. `pnpm run build` passed.
- **The shadcn docs' alias step breaks the Vite build today.** The docs say to add `"baseUrl": "."` and `paths` to `tsconfig.json` and `tsconfig.app.json`. create-vite 9.4.2 installs TypeScript 7.1.2, which fails with `TS5102: Option 'baseUrl' has been removed` (real run). `paths` alone (`"@/*": ["./src/*"]`) works: shadcn's alias check passed and the build passed. Vite also needs `resolve.alias` `'@' → path.resolve(__dirname, './src')` and `@types/node` (shadcn docs).
- **Real run, Next.js** (the nextjs pack's `create-next-app@16.5.3` argv, then `pnpm install`): `npx --yes shadcn@4.24.1 init --template next --base radix --preset nova --no-monorepo --yes` exited 0, wrote `components.json`, `components/ui/button.tsx`, `lib/utils.ts` and edited `app/globals.css`. No alias work: the generated `tsconfig.json` already has `"@/*": ["./*"]`.
- shadcn reaches its registry over the network ("Checking registry"); offline, init cannot run. This matches the packs' "no network → start by hand" rule (ADR 0009).
- **MUI**: `pnpm add @mui/material @emotion/react @emotion/styled` ([mui.com installation](https://mui.com/material-ui/getting-started/installation/), seen 2026-12-27). Next.js App Router: also `@mui/material-nextjs @emotion/cache`, and wrap `<body>` children in `AppRouterCacheProvider` from `@mui/material-nextjs/v15-appRouter` in the docs ([mui.com/material-ui/integrations/nextjs](https://mui.com/material-ui/integrations/nextjs/)). Package 9.6.0 also exports `./v16-appRouter`, and its peer range includes `next ^16.0.0` (npm `exports`/`peerDependencies`), so the pack should import `v16-appRouter` for Next 16.
- **Ant Design**: `pnpm add antd`; Next.js App Router: `pnpm add @ant-design/nextjs-registry` and wrap children in `<AntdRegistry>` in `app/layout.tsx` ([ant.design/docs/react/use-with-next](https://ant.design/docs/react/use-with-next), seen 2026-12-27).
- **Chakra UI v3**: `pnpm add @chakra-ui/react @emotion/react`, then `npx @chakra-ui/cli snippet add`, then wrap the app in `Provider` from `@/components/ui/provider` ([chakra-ui.com Vite](https://chakra-ui.com/docs/get-started/frameworks/vite), [Next app](https://chakra-ui.com/docs/get-started/frameworks/next-app), seen 2026-12-27). Real run in a Vite app: `npx --yes @chakra-ui/cli@3.38.0 snippet add </dev/null` exited 0 with no prompt and wrote `src/components/ui/{provider,color-mode,toaster,tooltip}.tsx`, adding `next-themes` and `react-icons`. The CLI fails with "Cannot find module '@chakra-ui/react'" if run before the package is installed, so order matters. Chakra's Vite guide also asks for a `paths` alias in `tsconfig.app.json`.
- **TanStack Query**: `pnpm add @tanstack/react-query`, optional `pnpm add -D @tanstack/eslint-plugin-query` ([installation](https://tanstack.com/query/latest/docs/framework/react/installation), seen 2026-12-27). For Next.js the docs' pattern is `app/providers.tsx` with a `getQueryClient()` that makes a new client per request on the server and one in the browser, default `staleTime: 60 * 1000`, and `HydrationBoundary` for prefetched data ([advanced SSR](https://tanstack.com/query/latest/docs/framework/react/guides/advanced-ssr), seen 2026-12-27).
- **Zustand**: `pnpm add zustand`; the Next.js guide page could not be read (it returned an empty page to a plain fetch). Peers: `react >= 18` (npm).
- **Redux Toolkit**: in the Next.js App Router, "no global stores": a `makeStore()` in `lib/store.ts` and a client `StoreProvider.tsx` that makes the store once per request; a SPA may use a module-level store ([redux-toolkit.js.org/usage/nextjs](https://redux-toolkit.js.org/usage/nextjs), seen 2026-12-27).
- **Pinning**: every CLI above saves `^` ranges (shadcn, Chakra snippet) and installs. To keep ADR 0017's exact pins, run the CLI, then re-pin with `pnpm add <pkg>@<exact> … --lockfile-only` in the pack's `after`, the same way the react-vite pack adds Vitest.

### 2. pnpm workspace (B3)

- A workspace is a `pnpm-workspace.yaml` at the root with a `packages:` list (for example `- "apps/*"`) ([pnpm.io/workspaces](https://pnpm.io/workspaces), [pnpm.io/pnpm-workspace_yaml](https://pnpm.io/pnpm-workspace_yaml), seen 2026-12-27). The lockfile is shared by default: one `pnpm-lock.yaml` at the root. Settings that shape resolution (`overrides`, `hoist`, `saveExact`, …) apply per project only with `sharedWorkspaceLockfile: false`; on the default shared lockfile pnpm reports which per-project entries it ignored (same page).
- Turborepo needs the same workspace file plus `turbo.json`, and recommends `apps/` and `packages/`, with no package nested inside another ([turborepo.com structuring a repository](https://turborepo.com/docs/crafting-your-repository/structuring-a-repository), seen 2026-12-27). So "pnpm workspaces" and "Turborepo" both start from the same `pnpm-workspace.yaml`.
- **create-next-app 16.5.3 writes its own `pnpm-workspace.yaml`** in the app (content: `ignoredBuiltDependencies: [sharp, unrs-resolver]`) (real run). Test with pnpm 10.24: in a root workspace listing `apps/*`, a nested `apps/b/pnpm-workspace.yaml` does not stop a root `pnpm install` from including `apps/b`. But `pnpm install` run inside `apps/b` treats `apps/b` as its own workspace root and writes a second `pnpm-lock.yaml` there. In a workspace the pack must move that file's settings to the root file and drop the nested one.
- Which apps belong in the list: only the Node ones. In an `apps` repo the backend may be Python or Go (`apps/backend/`), so the root file should list the JS apps by path (`apps/web`, `apps/web-staff`, `apps/mobile` when Expo), not `apps/*`.
- Effect on per-app installs: with a workspace, `pnpm install` runs once at the root; per-app commands become `pnpm --filter <name> run build` or keep running from inside the app folder, which uses the root lockfile. CI caches one lockfile. Each app's `package.json` keeps its own `packageManager`, but pnpm reads the root one.

### 3. SEO basics (C10 = "Basic: meta tags, sitemap, robots.txt, Open Graph")

- **Vite SPA**: a static `public/robots.txt` (Vite copies `public/` into `dist/` unchanged) and `<title>`, `<meta name="description">`, `og:title`, `og:description`, `og:type`, `og:url`, `og:image` and `twitter:card` in `index.html`. Built `dist/index.html` has no inline script (real run: one `<script type="module" src=…>` and one stylesheet), so the meta tags stay static.
- **Sitemap for Vite**: `vite-plugin-sitemap` 0.11.0 (MIT, 2026-11-16) "scans your dist folder" after build and writes `sitemap.xml` and `robots.txt`. Options: `hostname`, `dynamicRoutes`, `exclude`, `outDir`, `generateRobotsTxt`, `robots`, `readable` ([README](https://github.com/jbaubree/vite-plugin-sitemap), seen 2026-12-27). A client-routed SPA has only `index.html` in `dist/`, so without `dynamicRoutes` the sitemap lists `/` only. The routes must be listed by hand or from the router.
- **Next.js**: `app/robots.ts` returning `MetadataRoute.Robots` (`rules: { userAgent: '*', allow: '/' }`, `sitemap: '<origin>/sitemap.xml'`), `app/sitemap.ts` returning `MetadataRoute.Sitemap`, and `export const metadata: Metadata` with `metadataBase` and `openGraph` in `app/layout.tsx`. A static `app/opengraph-image.png` (or `.tsx` to generate one) adds the OG image ([robots](https://nextjs.org/docs/app/api-reference/file-conventions/metadata/robots), [sitemap](https://nextjs.org/docs/app/api-reference/file-conventions/metadata/sitemap), [metadata and OG images](https://nextjs.org/docs/app/getting-started/metadata-and-og-images), seen 2026-12-27).
- **Cache Components caveat**: the nextjs pack passes `--cache-components`. With it on, a sitemap that sets `lastModified: new Date()` is rendered on every request. To prerender it, the docs say: make the function `async`, add `'use cache'`, and set `cacheLife` (sitemap docs).
- The site origin is not in the questionnaire. Both stacks need it (`hostname`, `metadataBase`): read it from an env var (`VITE_SITE_URL` / `NEXT_PUBLIC_SITE_URL`) listed in `.env.example` (ADR 0016).
- C10 = "None (everything behind login)": generate `Disallow: /` in robots.txt and no sitemap. C10 = "Full": out of scope for this note (Lighthouse CI, structured data).

### 4. Design source absent (C7 = "HTML prototype in repo (docs/design/prototype.html)")

- No outside source decides this; it is a Buildstrata choice. Facts that bear on it: the `design-reviewer` agent in `agents/catalog.yaml` "Compares built screens to prototype/Figma". The README already has a "TODO:" list for things not generated (`templates/common/README.md.tmpl`). A generated placeholder HTML would look like a design and could be built against by mistake.
- Options: (a) a README TODO only; (b) a placeholder `prototype.html`; (c) a short `docs/design/README.md` that says where the prototype goes, plus a README TODO, and an agent/skill rule that stops with a clear message when the file is missing.

### 5. Several web builds (for example patient and staff)

- The generator today: `parts_of()` in `skills/bootstrap/scripts/generate.py` gives an `apps` repo at most one `web` part, `apps/web/`, gated on C1. `packs_of()` takes the stack from C2. There is one C2 answer, so both builds share one stack.
- Layouts: (a) `apps/web-patient/` and `apps/web-staff/`, each a full pack output (own `package.json`, Dockerfile, e2e smoke, CI job), shared code in `packages/ui/` through a pnpm workspace (Turborepo's recommended `apps/` + `packages/` shape, section 2); (b) one app with two entry points (Vite multi-page `build.rollupOptions.input`, or Next.js route groups `app/(patient)` and `app/(staff)`). (b) ships staff code to the patient bundle unless split carefully, and one deploy serves both audiences.
- shadcn already supports the (a) shape: `init --monorepo` and `add card -c apps/web` (shadcn Vite docs), with shared components in `@workspace/ui`.
- What the generator would need for (a): a list of web apps with a name and an audience each (a new question, or read from the accepted architecture). `parts_of()` must return one part per web app (`web-patient`, `web-staff`), each rendered with the web pack and `{name}`. Ports must differ per app (the pack's `health.port` is fixed at 5173 / 3000, so the second app needs `port_arg`). The root `pnpm-workspace.yaml` lists both, and CI, Makefile and compose get one entry each.

### 6. Security headers in the react-vite nginx image

- OWASP recommendations: `X-Content-Type-Options: nosniff`; `Referrer-Policy: strict-origin-when-cross-origin`; `Strict-Transport-Security: max-age=63072000; includeSubDomains; preload`, with a warning to read HSTS rules before using it; `Permissions-Policy: geolocation=(), camera=(), microphone=()`; CSP `frame-ancestors` in place of `X-Frame-Options` (else `X-Frame-Options: DENY`); `X-XSS-Protection: 0` (or leave it out). CSP "is complex to configure and maintain" ([OWASP HTTP Headers Cheat Sheet](https://github.com/OWASP/CheatSheetSeries/blob/master/cheatsheets/HTTP_Headers_Cheat_Sheet.md), seen 2026-12-27).
- nginx: `add_header` is inherited from the previous level "if and only if there are no add_header directives defined on the current level". `always` adds the header on every status code. `add_header_inherit merge` exists since 1.29.3 ([nginx ngx_http_headers_module](https://nginx.org/en/docs/http/ngx_http_headers_module.html), seen 2026-12-27). The pack's image is `nginx:1.30-alpine`, and its `nginx.conf` already sets every `add_header` at server level for this reason, so the security headers go there too.
- The Vite build emits no inline script, so `script-src 'self'` works. Emotion (MUI, Chakra) and antd's cssinjs inject `<style>` tags at run time, and Radix sets inline `style` attributes, so `style-src` needs `'unsafe-inline'` unless nonces are wired in. The API origin must be in `connect-src`.
- HSTS from the container only helps when TLS ends before it and the header passes through. HSTS on a host without HTTPS does nothing, but `preload` is hard to undo.

### 7. Mobile

- **Expo, real run**: `npx --yes create-expo-app@5.0.0 <name> --template default --no-install --no-agents-md </dev/null` exited 0 in 3 s with no prompt. It wrote `.gitignore`, `.vscode/`, `LICENSE` (MIT, Expo's), `README.md`, `app.json`, `assets/`, `scripts/`, `src/`, `tsconfig.json`, `package.json` with scripts `start`, `android`, `ios`, `web`, `lint` (`expo lint`), `reset-project`. It **also ran `git init` and made a first commit** ("Initial commit"); `--help` lists no flag to stop it. `--no-agents-md` skips `AGENTS.md` and `.claude/settings.json` ([docs.expo.dev/more/create-expo](https://docs.expo.dev/more/create-expo/), seen 2026-12-27). Templates: default, blank, blank-typescript, tabs, bare-minimum (`--help`). The package manager follows how it is called (`pnpm create expo` → pnpm).
- Expo tests: `npx expo install jest-expo jest @types/jest --dev` (pnpm: `pnpm expo install … --dev`), `"jest": { "preset": "jest-expo" }`, `"test": "jest"` ([docs.expo.dev/develop/unit-testing](https://docs.expo.dev/develop/unit-testing/), seen 2026-12-27). Lint: `npx expo lint` installs `eslint-config-expo` and writes `eslint.config.js` on first run ([docs.expo.dev/guides/using-eslint](https://docs.expo.dev/guides/using-eslint/), seen 2026-12-27). Typecheck: `tsc --noEmit`.
- Expo native folders: `npx expo prebuild` creates `android/` and `ios/` from `app.json`; new projects list them in `.gitignore` ([docs.expo.dev/workflow/prebuild](https://docs.expo.dev/workflow/prebuild/), seen 2026-12-27). Fastlane needs those folders, so with E12 = Fastlane the CI job runs `npx expo prebuild` before `fastlane`.
- **Flutter, real run**: `flutter create --org com.example --project-name demo_app --platforms ios,android --empty --no-pub <dir> </dev/null` exited 0 in under 1 s with no prompt. It wrote `android/`, `ios/`, `lib/main.dart`, `pubspec.yaml` (`sdk: ^3.14.0`, `flutter_lints: ^6.0.0`), `analysis_options.yaml` (`include: package:flutter_lints/flutter.yaml`), `.gitignore`, `.metadata`, `.idea/`, `*.iml`, `README.md`. It wrote **no `test/` folder** with `--empty`; without `--empty` the counter app comes with `test/widget_test.dart` (the docs' default). Commands: `flutter pub get`, `flutter analyze`, `flutter test`, `dart format --output=none --set-exit-if-changed .`, `flutter build appbundle`, `flutter build ipa`. Latest stable 3.50.4 (2026-12-21, Dart 3.14.4) from the [Flutter releases JSON](https://storage.googleapis.com/flutter_infra_release/releases/releases_macos.json), seen 2026-12-27.
- **Fastlane (E12)**: the Flutter guide runs `fastlane init` in `android/` and in `ios/`, edits each `Appfile`, writes a `Fastfile` with `upload_to_play_store` / `upload_to_testflight`, and recommends a `Gemfile` (`source "https://rubygems.org"`, `gem "fastlane"`) plus `Gemfile.lock` in each folder, run as `bundle exec fastlane <lane>`. On CI, secrets go in encrypted variables and Match handles iOS certificates ([docs.flutter.dev/deployment/cd](https://docs.flutter.dev/deployment/cd), seen 2026-12-27). `fastlane init` asks questions, so a pack writes `Gemfile`, `Appfile` and `Fastfile` itself. For App Store Connect, `app_store_connect_api_key(key_id:, issuer_id:, key_filepath: | key_content:)` replaces a password ([docs.fastlane.tools/app-store-connect-api](https://docs.fastlane.tools/app-store-connect-api/), seen 2026-12-27). fastlane 2.243.0 needs Ruby >= 3.3.0 (RubyGems API), and macOS ships Ruby 2.6, so a Ruby toolchain check is needed.

## Not verified

- The packs pin pnpm 12.30.1. The runs used pnpm 10.24.0, so the nested-workspace result and the installs were not re-run on 12.30.1.
- Next.js with MUI, antd, Chakra, TanStack Query, Zustand or RTK was not built. Only shadcn on Next and shadcn and Chakra on Vite were run. The MUI `v16-appRouter` import comes from the package exports, not from a docs page or a build.
- The shadcn `--preset nova` name was accepted by the CLI, but the presets are not listed in `--help`. Whether `--preset` can be left out with no prompt and no TTY was not tried.
- The CSP in the recommendation was not tested in a browser against each UI kit.
- `vite-plugin-sitemap` 0.11.0 was not installed or run. Its README examples are for Vue.
- Zustand's Next.js guide was not read (empty page to a plain fetch).
- The Expo app was not installed, tested or linted; `expo lint` on first run may still ask a question without a TTY. `npx expo prebuild` and every Fastlane lane were not run (no signing keys, no Ruby 3.3 here). Flutter `analyze` and `test` were not run on the generated app.
- Codemagic, Bitrise and Xcode Cloud (other E12 options), Native (Swift + Kotlin) and PWA (other E2 options), and Angular, SvelteKit and Vue (other C2 options) were not researched.

## Recommendation

**Each answer becomes a step in the pack's `create.after`, pinned, run after the generator; anything the pack cannot do lands as a README TODO.** Pins below are the versions seen on 2026-12-27; the runner-up and the reason are given per item.

### C4 UI / styling

| Answer | react-vite (in the app folder) | nextjs |
|---|---|---|
| shadcn/ui + Tailwind | `pnpm add tailwindcss@4.3.5 @tailwindcss/vite@4.3.5 --lockfile-only`; `pnpm add -D @types/node@26.6.12 --lockfile-only`; pack files: `vite.config.ts` with `tailwindcss()` and `resolve.alias`, `src/index.css` = `@import "tailwindcss";`, `paths` (no `baseUrl`) in both tsconfigs; then `pnpm install` and `npx --yes shadcn@4.24.1 init --template vite --base radix --preset nova --no-monorepo --yes` (`--monorepo` in a B3 workspace); then re-pin the added packages exactly | `npx --yes shadcn@4.24.1 init --template next --base radix --preset nova --no-monorepo --yes` after `pnpm install`; Tailwind is already there |
| Tailwind only | the Tailwind lines above, no shadcn | nothing: `--tailwind` already does it |
| MUI | `pnpm add @mui/material@9.6.0 @emotion/react@11.14.0 @emotion/styled@11.14.1` | same, plus `@mui/material-nextjs@9.6.0 @emotion/cache@11.14.0`; layout wraps children in `AppRouterCacheProvider` from `@mui/material-nextjs/v16-appRouter`; drop `--tailwind` |
| Ant Design | `pnpm add antd@6.7.5` | same plus `@ant-design/nextjs-registry@1.3.0`; `<AntdRegistry>` in the layout; drop `--tailwind` |
| Chakra UI | `pnpm add @chakra-ui/react@3.38.0 @emotion/react@11.14.0`, install, then `npx --yes @chakra-ui/cli@3.38.0 snippet add`; wrap `main.tsx` in `Provider` | same; `Provider` in `app/layout.tsx`; drop `--tailwind` |
| Custom design system | nothing; README TODO naming the design system to wire in | same |

Runner-up: a README TODO for every C4 answer (what the README said before). It lost because C4 is always asked and its default is shadcn, so the default path would never be generated.

Because shadcn installs packages itself, the pack's "generate does not install" rule (stack-packs research, 2026-12-25) needs an exception for C4. That exception goes in the ADR.

### C5 state and data fetching

- **TanStack Query + Zustand**: `pnpm add @tanstack/react-query@5.108.11 zustand@5.1.1`, `pnpm add -D @tanstack/react-query-devtools@5.108.11 @tanstack/eslint-plugin-query@5.108.11`. Vite: `src/lib/query-client.ts` (one `QueryClient`) and the provider in `main.tsx`; `src/store/` with one example store (it falls under the pack's coverage `logic` glob already). Next: `app/providers.tsx` with the per-request `getQueryClient()` from the TanStack SSR guide (`staleTime: 60 * 1000`), and a Zustand store created per request through context, not a module singleton.
- **Redux Toolkit (+ RTK Query)**: `pnpm add @reduxjs/toolkit@2.17.0 react-redux@9.3.3`. Vite: `src/store/index.ts` with `configureStore` and an empty `createApi` slice. Next: `lib/store.ts` with `makeStore()` and `app/StoreProvider.tsx`, as in the RTK Next.js guide.
- **React Context only**: nothing installed.

### B3 workspace

When B2 asks for a single repo and B3 is "pnpm workspaces" or "Turborepo", write a root `pnpm-workspace.yaml` that lists the JS apps by path, for example:

```yaml
packages:
  - "apps/web"
  - "apps/mobile"   # only when E2 = React Native (Expo)
ignoredBuiltDependencies:
  - sharp
  - unrs-resolver
```

Move the settings from create-next-app's own `pnpm-workspace.yaml` to the root file and drop the app's copy (add it to the pack's `drop` when the repo is a workspace). Write a root `package.json` (`private: true`, `packageManager: pnpm@12.30.1`). The root Makefile runs `pnpm install` once at the root. For Turborepo, also a `turbo.json` with `build`, `lint`, `test` tasks and `turbo@2.11.17` in root devDependencies. Runner-up: no root workspace, each app installs on its own. It lost because B3's answer would then change nothing.

### C10 SEO

- **Basic**, Vite: `public/robots.txt` (`User-agent: *`, `Allow: /`, `Sitemap: <origin>/sitemap.xml`); meta and Open Graph tags in `index.html` from the project name and A-section summary; `vite-plugin-sitemap@0.11.0` with `hostname: process.env.VITE_SITE_URL`, `generateRobotsTxt: false` (the static file wins), and a `dynamicRoutes` list with a comment to keep it in step with the router; `VITE_SITE_URL` in `.env.example`.
- **Basic**, Next: `app/robots.ts`, `app/sitemap.ts` (async, `'use cache'`, `cacheLife('days')` because the pack turns on Cache Components), `metadata` with `metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? 'http://localhost:3000')` and `openGraph` in `app/layout.tsx`; `NEXT_PUBLIC_SITE_URL` in `.env.example`.
- **None**: robots.txt with `Disallow: /`, no sitemap.
- Runner-up for Vite: a hand-written `public/sitemap.xml`. It lost because it goes stale on the first new route; the plugin at least reads the hostname from env.

### C7 design source missing

Option (c): generate `docs/design/README.md` ("Put the HTML prototype here as `prototype.html`; the design reviewer compares built screens to it"), add a README TODO ("docs/design/prototype.html is the design source (C7) but is not in the repo yet"), and have the frontend and design-review agents stop and ask when the file is missing. Never write a placeholder `prototype.html`: an empty file looks like a design and would be built against. Runner-up: README TODO only. It lost because nothing in the repo tells the agents where the file belongs.

### Several web builds

Layout (a): `apps/web-<audience>/` per build, same C2 pack for each, shared code in `packages/ui/` when B3 is a workspace (shadcn `init --monorepo`). The generator needs: a source for the list (a new question in `data/questionnaire.yaml`, for example "Web apps (one per audience)", or a field the accepted architecture writes); `parts_of()` returning one `web-<name>` part per entry; a port per app (5173, 5174, … / 3000, 3001, …) passed with the pack's `port_arg`; one CI job, Makefile target and compose service per app. Runner-up: one app with two entry points. It lost because the staff and patient apps then share one bundle and one deploy, which is what the ADR asked to avoid. A new question goes through the `decide` skill, so this needs its own ADR.

### Security headers (react-vite `nginx.conf`, server block, next to the existing `Cache-Control` line)

```nginx
add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; font-src 'self' data:; connect-src 'self' ${API_ORIGIN}; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'" always;
add_header X-Content-Type-Options "nosniff" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
add_header Permissions-Policy "geolocation=(), camera=(), microphone=()" always;
# add_header Strict-Transport-Security "max-age=63072000; includeSubDomains" always;  # turn on once the site is HTTPS-only
```

Fill `connect-src` with the API origin at generate time (from the API base URL in `.env.example`), or use the official nginx image's envsubst templates. Ship HSTS commented out, without `preload`, and add a README TODO to turn it on: on a host that is not HTTPS-only it can lock users out, and `preload` is hard to undo (OWASP). For Next.js, the same values go in `next.config.ts` `headers()`; Next needs `script-src 'unsafe-inline'` or nonces for its inline bootstrap script, which was not verified here. Runner-up: headers only at the load balancer. It lost because the image would then be unsafe wherever it runs.

### Mobile stack packs (new: `stack-packs/expo`, `stack-packs/flutter`)

| | Expo (E2 = React Native (Expo)) | Flutter (E2 = Flutter) |
|---|---|---|
| toolchain | node-pnpm, same floor as the web packs | flutter, check `flutter --version`, floor 3.50.4 |
| create | `npx --yes create-expo-app@5.0.0 {name} --template default --no-install --no-agents-md`, then drop `.git/` (it runs `git init`), `LICENSE` (Expo's MIT text; the project's own licence comes from Buildstrata), `README.md`, `.vscode/**` | `flutter create --org {org} --project-name {snake_name} --platforms {E3: ios,android} --no-pub {name}` (without `--empty`, so `test/widget_test.dart` comes with it); drop `README.md`, `.idea/**`, `*.iml` |
| after | `npm pkg set packageManager=pnpm@12.30.1`; `pnpm add -D jest-expo@58.0.18 jest@30.5.2 @types/jest @testing-library/react-native@14.1.1 eslint-config-expo@58.0.4 --lockfile-only`; pack files `jest.config` (`preset: "jest-expo"`) and `eslint.config.js` | none |
| install / lint / test / format | `pnpm install` / `pnpm exec expo lint` / `pnpm exec jest` / none (match the web packs) | `flutter pub get` / `flutter analyze` / `flutter test` / `dart format --output=none --set-exit-if-changed .` |
| build | `pnpm exec expo prebuild --no-install` then the platform build | `flutter build appbundle`, `flutter build ipa` |
| E12 = Fastlane + GitHub Actions | per platform folder: `Gemfile` (`gem "fastlane", "2.243.0"`), `fastlane/Appfile` (package name / bundle id from E8 flavours), `fastlane/Fastfile` with lanes `beta` (`upload_to_testflight` with `app_store_connect_api_key`; `upload_to_play_store` track `internal`) and `release`; CI job on a tag with `ruby/setup-ruby` (Ruby 3.3+) and `bundle exec fastlane <lane>`; secrets named in `.env.example` and README. Expo runs `expo prebuild` first | same, in `android/` and `ios/` |
| other E12 answers | README TODO | README TODO |

Runner-up for Expo builds: EAS Build (`eas-cli` 28.5.0, MIT). It is not an E12 option and needs an Expo account, so it stays a README note. Pins in this table expire fast (create-expo-app 5.0.0 is 17 days old, Flutter 3.50.4 six days old); the version-bump owner from roadmap open question 4 covers these packs too.
