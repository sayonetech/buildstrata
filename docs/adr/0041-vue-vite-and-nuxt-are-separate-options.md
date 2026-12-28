# 0041: "Vue (Vite SPA)" and "Nuxt" are separate web options

- Status: Accepted
- Date: 2026-12-28
- Issue: [#94](https://github.com/sayonetech/buildstrata/issues/94)

## Context

"Vue / Nuxt" is the only Vue answer to C2, and its pack is Nuxt with server-side rendering on. In the #82 trial the
requirements asked for plain Vue 3 + Vite with Vue Router and Pinia, as a single-page app (C6), and got Nuxt with SSR
and no Pinia.

## Decision

- C2's "Vue / Nuxt" is split into "Vue (Vite SPA)" and "Nuxt".
- "Vue (Vite SPA)" gets a new stack pack: Vue 3, Vite, Vue Router and Pinia. It follows ADR 0009's pack format, and
  its versions and tools come from a research note before it is built (`decide`).
- The Nuxt pack honours C6: C6 = SPA sets `ssr: false`.

The maintainer decided this on 2026-12-28.

## Consequences

- One more web pack to build, pin and keep in CI.
- Profiles that answered "Vue / Nuxt" map to "Nuxt", which is what they generated.
- C4's Vue default (ADR 0042) applies to both options.
