---
name: project-conventions
description: Use when writing, naming, testing or reviewing code in this repo, or when unsure where a file goes, which command to run or which rule applies.
---

# Conventions of this repo

This repo holds the Next.js (React) part of SlotWise. `CLAUDE.md` has the whole project's stack and rules, and wins if this skill disagrees with it; report the gap.

## Commands

- Build, run, test and lint only with commands written in the `Makefile` or in `CLAUDE.md`, "Commands". Run `make setup` once first.
- A command you need is missing: add a `Makefile` target and its line in `CLAUDE.md` in the same change.

## Where things go

- Requirements and their status: skill `requirements-lifecycle`. Decisions: skill `new-adr`.
- Each feature's spec, plan, research and verification: `docs/superpowers/{specs,plans,research,verification}/YYYY-MM-DD-<topic>.md`.
- How the system works now: `docs/system/`.
- Source and test folders: no stack pack sets them yet. Follow the layout already in the repo; the first feature that sets one records it here.
- Never commit secrets, real personal data or files that can be rebuilt.

## Naming

- Branching: GitHub Flow. Branch names say what the change is: `feat/<ID>-<topic>`, `fix/<ID>-<topic>`.
- Commits: Conventional Commits.
- Feature files: `YYYY-MM-DD-<topic>.md`. ADRs: `NNNN-<title>.md`.

## Code and tests

- Lint and format: Stack defaults (the language's usual formatter and linter). Run them before every commit; the pre-commit hook runs them too.
- Web test coverage: 70% on hooks, utils and state logic (UI covered by component + Playwright tests).
- Mobile test coverage: 80% line coverage.
- End-to-end tests: Yes, Playwright. Scope: Critical paths + features Claude tested in the browser.
- Performance: API p95 under 500 ms, Lighthouse 90+ on key pages, JS bundle size limit in CI.
- PR description: Summary + Evidence + Merge danger (one-way / two-way door, blast radius). The PR template has the sections.
- Test approach, backend coverage, the review rule and the definition of done: `CLAUDE.md`, "How we work".
- A change is tested by a test that fails without it. Never skip, xfail, quarantine, retry, delete or loosen a test to get green. If you cannot fix it now, say so and let the human decide; a late merge is acceptable.
