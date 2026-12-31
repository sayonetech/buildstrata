# 0051: Living docs in docs/system/ are one file per capability

- Status: Accepted
- Date: 2026-12-31
- Issue: [#173](https://github.com/sayonetech/buildstrata/issues/173)
- Research: [2026-12-31-living-docs-layout](../research/2026-12-31-living-docs-layout.md)

## Context

Specs in `docs/superpowers/specs/` are dated records of what each feature set out to do. Once a feature is
finished, `buildstrata:archive` folds its spec into `docs/system/`, the living docs that say how the product behaves
now (workflow step 8). Generated projects already have the folder, with no format.

## Decision

1. **One file per capability:** `docs/system/<capability>.md`, named for an area of the product (`bookings.md`,
   `billing.md`), not for a feature. A feature that touches several areas updates each file.
2. **Current behaviour only.** The fold adds, replaces or removes rules so the file reads as the product is today;
   history stays in the specs and git.
3. **Every rule cites its source** as `<spec path> AC-n`, because criterion numbers are unique only inside one spec
   (ADR 0049).
4. **Only passed criteria are folded.** A criterion that did not pass in the verification note stays out until it
   does.

The maintainer chose the layout on 2026-12-31.

## Options considered

- **One file per capability (chosen):** the current rules for an area are in one place; the idea comes from
  OpenSpec's living specs (credited in ACKNOWLEDGMENTS.md; nothing copied).
- **One file per feature:** simpler, but an area's rules spread across many files.
- **No living docs:** the reader has to replay every dated spec to know the current behaviour.

## Consequences

- `archive` decides which capability files a feature touches and writes the fold; a script checks that each folded
  rule cites a spec path and a criterion that exists and passed.
- `research` and `brainstorming` read `docs/system/` first, to start from current behaviour.
