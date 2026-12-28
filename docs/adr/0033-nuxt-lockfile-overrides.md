# 0033: The Nuxt pack overrides tar, minimatch and glob, and accepts four false-positive Nuxt advisories by ID (#101)

- Status: Proposed
- Date: 2026-12-28
- Issue: #101
- Research: [docs/research/2026-12-28-nuxt-lockfile-advisories.md](../research/2026-12-28-nuxt-lockfile-advisories.md)

## Context

A freshly generated Nuxt app failed its own CI dependency scan (OSV-Scanner over `pnpm-lock.yaml`) on the first push: 32 advisories in five packages. nuxt 4.7.1 is the newest 4.x, and every parent of the vulnerable packages is at its newest release, so raising a pin fixes nothing.

## Decision

1. Three pnpm overrides, each scoped to the vulnerable range only: `"tar@<8.0.2": "8.2.2"`, `"minimatch@<11.0.8": "11.0.28"`, `"glob@<14.0.6": "14.0.9"`.
2. They live once, in `files/pnpm-workspace.yaml`. A new pack key, `create.seed`, copies that file into the generated project after `create.run` and before `create.after`, so the `pnpm add` steps write a lockfile that records them and the project's frozen install matches it. Seeds are generator-only, relative, not templates, and checked like argv elements.
3. `files/osv-scanner.toml` accepts the four Nuxt advisories (GHSA-f3x9-2chm-73c8, GHSA-hf59-9xwc-2g4p, GHSA-vjh5-4x84-xrqp, GHSA-96x6-fvhx-49hg) by ID, each with a reason and `effectiveUntil = 2027-03-31`. Their OSV records leave the 3.x range open-ended, so 4.7.1 matches though it carries the fix.

## Options considered

- Raise the Nuxt pin: no newer 4.x release exists.
- Write the overrides with a `create.after` step (`pnpm config set ... overrides '<json>' --json`) and again in `files/`: worked in the research, but the JSON is outside the characters a pack's argv may hold, and it keeps the list in two places.
- Ignore everything in `osv-scanner.toml`: hides 25 advisories that have a fixed version.

## Consequences

- The first scan is clean: 25 advisories fixed, 7 filtered with a printed reason.
- tar 8 breaks node-pre-gyp's own `install` command. It only matters if a project adds a native addon built through node-pre-gyp; that project then narrows or drops the tar override.
- When the advisory records are corrected the scan prints "unused ignores"; when an entry expires the finding comes back. Either way someone looks. The monthly pin report should drop each override once its parent moves to the fixed major.
- pnpm 12 refuses, by default, a lockfile entry published less than a day ago (`minimumReleaseAge`). An override pinned to a release younger than that fails the project's frozen install until it is a day old, so pick override versions at least a day old (seen in the check of this change, 2026-12-28).
- Other JS packs were not scanned; they may need the same treatment (follow-up on #101).
