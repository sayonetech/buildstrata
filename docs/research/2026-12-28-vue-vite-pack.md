# The Vue (Vite SPA) stack pack and the C4 libraries the web packs set up (ADR 0041, ADR 0042)
Date: 2026-12-28   Needs: ADR 0041 gives "Vue (Vite SPA)" its own pack (Vue 3, Vite, Vue Router, Pinia) in ADR 0009's format, with versions and tools from real runs; ADR 0042 makes each non-React web pack set up its default C4 library (Nuxt UI for Vue and Nuxt, Angular Material, shadcn-svelte). Every step runs without a prompt, every version is pinned exactly, and the pack passes `tests/stackpacks/smoke.py` (install, test, coverage, lint, format check, type check, build, e2e, health) on this Mac before CI.

## Options for the Vue starter
| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| **create-vue** (`npm create vue`) | The Vue team's official scaffolder: TypeScript, Vue Router, Pinia, Vitest, Playwright, ESLint, Prettier, each a flag; any flag skips every prompt; `--bare` leaves out the demo pages. 3.20261210.1. | MIT (its templates CC0 1.0) | yes: released 2026-12-10 |
| create-vite `vue-ts` | Vue + Vite only; Router, Pinia, tests, lint and e2e would all be added by hand. 9.4.2 (the React pack's generator). | MIT | yes |

create-vue gives the ADR's stack in one run, so the pack uses it and pins every package it adds.

## Findings
- create-vue flags: any feature flag skips the prompts; `--bare` "trims the boilerplate", keeping `src/main.ts`, `router/` and `stores/` (https://github.com/vuejs/create-vue/blob/main/index.ts and `utils/trimBoilerplate.ts`, through Context7 `/vuejs/create-vue`, seen 2026-12-28). A run of `create-vue@3.20261210.1 probe --ts --router --pinia --vitest --playwright --eslint --prettier --bare` wrote package.json, eslint.config.ts (eslint-plugin-vue, @vue/eslint-config-typescript, oxlint, Playwright and Vitest rules), tsconfig.{app,node,vitest}.json, playwright.config.ts and no install (run 2026-12-28).
- Its devDependencies include `vite-plugin-vue-devtools` (a browser panel) and `@tsconfig/node26` / `@types/node` 26; the pack drops the panel and uses Node 22's config and types, the version its CI and image run.
- Versions pinned (npm `latest`, seen 2026-12-28): vue 3.5.48, vue-router 5.7.7, pinia 4.1.1, vite 8.4.6, @vitejs/plugin-vue 6.1.2, vitest 5.1.2, @vue/test-utils 2.6.0, vue-tsc 3.4.5, typescript 6.0.3 (vue-tsc needs its compiler API, as in the Nuxt pack), eslint 10.17.0, eslint-plugin-vue 10.14.0, @vue/eslint-config-typescript 14.9.0, prettier 3.10.3, @playwright/test 1.66.1, jsdom 31.3.0.
- oxlint and eslint-plugin-oxlint 1.100.0 were released on 2026-12-28; pnpm's `minimumReleaseAge` (one day) refused them, so the pack pins 1.99.0 (2026-12-21) (smoke run, 2026-12-28).
- pnpm 12 stops on a dependency's install script it was not told about: `vue-demi` (through Nuxt UI) and vue-router's agent skills. `pnpm-workspace.yaml` sets `allowBuilds: vue-demi: false` (its script only switches between its Vue 2 and Vue 3 builds) and `permissions: vue-router: skills: false`, as the Nuxt pack does (smoke runs, 2026-12-28).
- The pack's templates cannot use Vue's `{{ }}` interpolation (the bootstrap's renderer reads it as a tag), so the page binds text with `v-text` and `:label`.
- The starter's eslint.config.ts is formatted for its own 100-column Prettier settings; the pack keeps Prettier's default and reformats that one file once, at create time.

## The C4 libraries
- Nuxt UI 4.13.3 (MIT, released 2026-12-16). Vue: `ui()` from `@nuxt/ui/vite`, `app.use(ui)` from `@nuxt/ui/vue-plugin`, `@import "tailwindcss"; @import "@nuxt/ui";` in the CSS, the app inside `<UApp>`. Nuxt: `modules: ['@nuxt/ui']` and the same CSS (https://ui.nuxt.com/docs/getting-started/installation/vue and /nuxt, through Context7 `/websites/ui_nuxt`, seen 2026-12-28). Both packs pass the smoke run with it (2026-12-28).
- Angular Material 22.3.5 (MIT, 2026-12-23): plain-CSS projects use a prebuilt Material 3 theme (`azure-blue.css`, light) instead of Sass; buttons are `matButton="filled"` with `MatButton` from `@angular/material/button` (https://github.com/angular/components guides/theming.md and src/material/button/button.md, through Context7 `/angular/components`, seen 2026-12-28). The pack imports the theme from `src/styles.css` (pack commands may not hold the JSON a `ng config` call would need); smoke run passed (2026-12-28).
- shadcn-svelte 1.8.2 (MIT, 2026-11-25): `init` asks for each alias and the CSS update unless every answer is a flag; given none, it stops with exit code 0 and writes nothing, so every answer is passed: `--preset nova --base-color neutral --css src/app.css --lib-alias=#lib ...` and `--overwrite` (the CSS update). The aliases are SvelteKit's `#lib` package imports, which `sv create` 1.12.1 writes; `$lib` is rejected because the project's tsconfig does not define it. `init` needs `src/app.css` to import Tailwind first, so the pack seeds that file. `add button --yes --no-deps-install` then copies the Button (https://github.com/huntabyte/shadcn-svelte/blob/shadcn-svelte@1.8.2/docs/content/cli.md, through Context7, seen 2026-12-28; probe runs and smoke run, 2026-12-28). Its packages, pinned: cn 0.5.2, tailwind-variants 3.3.1, tw-animate-css 1.5.0, @lucide/svelte 1.96.0, @fontsource-variable/geist 6.0.1.
- The Button passes a caller's `href` to an `<a>`; eslint-plugin-svelte's `no-navigation-without-resolve` flags it, so the pack turns that rule off for `src/lib/components/ui/**` only.
- spartan/ui, shadcn-vue and Skeleton (the other ADR 0042 options) have CLIs that ask questions; the packs set up Tailwind for them and their conventions docs give the commands to run once.

## Not verified
- shadcn-vue's and spartan/ui's own CLIs were not run.
- Nuxt UI's fonts module fetches Google Fonts at build time; the smoke runs had network access. A build with no network was not tried.

## Recommendation
create-vue with every version pinned, as built. Runner-up: create-vite `vue-ts`, which lost because Router, Pinia, the tests and the lint setup would all be ours to keep.
