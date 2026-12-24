# Contributing to SlotWise

## Set up

Run `make setup` once after cloning. It installs the project's tools and git hooks and the Claude Code plugins the workflow uses.

## Before you start

- Work comes from GitHub Issues. Pick an issue, or ask for one to be created; the requirement ID goes in the issue and in the PR.
- Read `CLAUDE.md` (the rules for this repo) and `STATE.md` (where the project is).
- Features follow the flow in `README.md`, "How we build a feature".

## Making a change

- Branching: GitHub Flow.
- Commit messages: Conventional Commits.
- Tests: TDD for core/business logic only.
- Keep each PR to one change that can be reviewed in one sitting.

## Review

- Claude review + 1 human approval.
- The PR description has: Summary + Evidence + Merge danger (one-way / two-way door, blast radius).
- Fix every review finding or say why not, then ask for a re-review.
