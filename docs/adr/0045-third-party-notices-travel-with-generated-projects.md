# 0045: Third-party notices travel with each generated project

- Status: Accepted
- Date: 2026-12-28
- Issue: [#114](https://github.com/sayonetech/buildstrata/issues/114) (Parts 1 and 3)
- Research: [docs/research/2026-12-28-third-party-notices-in-generated-projects.md](../research/2026-12-28-third-party-notices-in-generated-projects.md)

## Context

The stack packs write files adapted from other projects' templates (create-next-app, create-vite, Flutter, Django and
others), and every generated repository gets the mise launcher. Each adapted file had a one-line credit pointing at
Buildstrata's `stack-packs/THIRD_PARTY_NOTICES.md`, so the generated project held no licence text. MIT and BSD-3-Clause
ask for the notice to travel with copies; Apache-2.0 asks for a copy of the licence.

## Decision

- The generator writes a `THIRD_PARTY_NOTICES.md` into each repository, with only the sections whose files that
  repository received: each lists those files under their generated paths, the upstream link and the full licence text.
  A repository with no adapted file gets none.
- Buildstrata keeps two sources: `stack-packs/THIRD_PARTY_NOTICES.md` (the packs) and a root `THIRD_PARTY_NOTICES.md`
  (the mise launcher and the files in this repository adapted from Superpowers). `NOTICE` names both.
- The credit line in each adapted file says "see THIRD_PARTY_NOTICES.md at the repository root".
- A test fails when a generated file says it is adapted but is not listed, when a notices file lists a path that does not
  exist, and when a generated credit line still points at Buildstrata.

What users may do with the files Buildstrata generates (#114 Part 2) is not decided here: it waits for a legal check.

The maintainer decided this on 2026-12-28 (Parts 1 and 3 now, Part 2 left open).

## Options considered

- **Per-project notices with only what the repository holds** (chosen).
- **Copy the whole notices file into every project:** simpler, but lists code the project does not contain.
- **Rewrite every adapted file from scratch:** no notice needed, but hard to show for short template files.

## Consequences

- Every generated repository gets `THIRD_PARTY_NOTICES.md` (at least the mise launcher's entry).
- Adding an adapted file to a pack means adding it to the notices file; the tests catch a missing entry.
