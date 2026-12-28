# 0042: C4 defaults for Angular, Vue / Nuxt and SvelteKit

- Status: Accepted
- Date: 2026-12-28
- Issue: [#103](https://github.com/sayonetech/buildstrata/issues/103) (item 11), [#105](https://github.com/sayonetech/buildstrata/issues/105) (item 12), [#108](https://github.com/sayonetech/buildstrata/issues/108)
- Research: [docs/research/2026-12-28-c4-ui-default-non-react.md](../research/2026-12-28-c4-ui-default-non-react.md)

## Context

C4 ("UI / styling") defaults to "shadcn/ui + Tailwind", and its four component libraries are React-only (`option_if`).
With Angular, Nuxt or SvelteKit, only "Tailwind only" and "Custom design system" remain, and nothing is recommended.

## Decision

C4's options and default depend on C2. The maintainer accepted the research note's recommendation on 2026-12-28.

| C2 | Options (default first) |
|---|---|
| Angular | Angular Material, spartan/ui + Tailwind, Tailwind only, Custom design system |
| Vue (Vite SPA), Nuxt | Nuxt UI (Vue: its Vue build), shadcn-vue + Tailwind, Tailwind only, Custom design system |
| SvelteKit | shadcn-svelte + Tailwind, Skeleton, Tailwind only, Custom design system |
| React, Next.js | unchanged |

PrimeNG and PrimeVue are not offered: their current releases need a commercial licence key (see the research note).
Other libraries stay reachable through "Other".

## Consequences

- Each of these web packs sets up its default library, and its stack conventions doc names it.
- C4's default is no longer a single string. The per-C2 defaults live in `defaults/house-defaults.yaml` with a
  `when:` condition, and the questionnaire's `option_if` lists the new options.
- Not verified yet: that each library installs without a prompt in the packs' pinned setups. That is checked when
  each pack is changed.
