# SlotWise

Appointment booking for a chain of 12 small clinics: patients book on a web portal or mobile app, front desk and doctors use a staff dashboard.

`CLAUDE.md` holds the rules for people and coding agents working in this repo. `ROADMAP.md` has the phases and `STATE.md` says where the project is.

## Getting started

Run `make setup` once after cloning. It first checks that the programs this repo needs are installed, and stops with how to get any that are missing (`.buildstrata/tools.json` lists them). Then it installs this repo's dependencies and git hooks, then the Claude Code plugins the workflow uses. If Claude Code or Buildstrata is missing, it prints the commands that install them and carries on.

Before the first pull request, put the real owner in `CODEOWNERS` (it names a placeholder): Buildstrata does not know your GitHub users or teams.

## Start the app

`make setup` installs the dependencies. `make dev` then runs the app, which answers on http://localhost:8000/health. `make test` runs the first test. `make seed` loads the seed data.

`.claude/settings.json` makes Claude ask before it edits the known files that configure what `make test` and `make lint` run. This narrows the gap and does not close it: ordinary test files and application code are not on that list, and `make test` runs them without asking.

## Run it locally

1. **Programs.** `make setup` checks for the programs below and stops with how to get any that are missing (`.buildstrata/tools.json` lists them).
2. **Create the apps that are not there yet.**
   - `this folder` (FastAPI): if there is no `pyproject.toml` there, the app was not created. Run `/buildstrata:bootstrap` again in the workspace folder (the one with the workspace's `project-profile.yaml`): it offers the project generator again; answer yes. Install what it says is missing first.
3. **Dependencies.** `make setup` installs each app's dependencies.
4. **Settings.** Copy the example settings and fill in what is empty: `cp .env.example .env`. `.env` is never committed.
5. **Services.** `make services` starts db, cache, mailpit in Docker and waits until they are ready. Mailpit shows the mail the apps send at http://localhost:8025.
6. **Database.** `make seed` loads the seed data (safe to run twice).
7. **Run.** `make dev` starts the app: the app on http://localhost:8000/health.
8. **Check.** `make test`, `make lint`, `make typecheck` run what CI runs.

To run everything in containers instead: `make up` builds each app's image and starts it with the services. `make down` stops it all.

## Base images

The Dockerfile pins each base image by digest (`image:tag@sha256:...`), so every build uses the same image. A new build of the same tag, such as a security fix, reaches this repo only when the digest moves.
Renovate raises that as one weekly PR, "docker base image digests", which merges on its own once CI is green.
To bump one by hand, `docker buildx imagetools inspect <image:tag>` prints the digest to use (its first `Digest:` line, which covers every platform).

## How we build a feature

Every feature follows the same steps. Each step is a Superpowers skill; start it by describing the work to Claude, or type `/` and its name. The Buildstrata skills named under a step join it when they are installed.

1. `superpowers:brainstorming`: turns the idea into a spec you approve, saved in `docs/superpowers/specs/`. Buildstrata adds `buildstrata:research`, the spec template (requirement ID, copy, states, roles, numbered acceptance criteria), `buildstrata:discuss` for open questions, `buildstrata:ui-spec` for screens and `buildstrata:api-contract` for API changes.
2. `superpowers:writing-plans`: turns the approved spec into a plan with one small task per step, saved in `docs/superpowers/plans/`. Buildstrata adds `buildstrata:plan-check`, `buildstrata:estimate` and `buildstrata:issues`.
3. `superpowers:subagent-driven-development`: carries out the plan task by task in a git worktree, one commit per task, with `superpowers:test-driven-development` for the tests. The project agents in `.claude/agents/` do the work.
4. `superpowers:verification-before-completion`: proves each acceptance criterion with evidence before anything is called done, saved in `docs/superpowers/verification/`. Buildstrata adds `buildstrata:chrome-verify` for a browser walkthrough.
5. `superpowers:requesting-code-review`: has the change reviewed before it merges: a draft PR, an AI review, every finding fixed, then a person's review as the review rule in `CLAUDE.md` says.
6. `superpowers:finishing-a-development-branch`: merges or closes the branch and cleans up. Buildstrata adds `buildstrata:archive`, which folds the spec into `docs/system/` and updates the project documents.

In this repo, `/build-feature` walks these steps in order, and the project skills in `.claude/skills/` join them: `requirements-lifecycle` (a requirement's status), `impact-check` (what a change touches), `project-conventions` and `new-adr` (while building), `db-migration` (database changes, in the repo that holds the backend) and `release-check` (before a release).

Bug fixes and small changes (one module, under about a day) take the lite track: a short brainstorm (the spec goes in the PR description), a short plan, tests, verification, then finish.

## Project documents

- `docs/REQUIREMENTS.md`: requirements by ID, with their status. The documents the project started from are in `docs/requirements/source/`.
- `docs/adr/`: architecture decisions, one numbered file each.
- `docs/system/`: how the system works now.
- `docs/estimation/`: the estimate and the log of changes to it.
- `docs/superpowers/`: specs, plans, research and verification notes for each feature.
- `project-profile.yaml`: the answers this repo was generated from.

## Licence

This repo has no `LICENSE` file: the licence is the owner's decision. Add a `LICENSE` file at the repo root when it is made, and say which licence it is here.

## Not generated yet

- TODO: the config module that checks the variables in `.env.example` at startup, and a CI check that `.env.example` lists every variable the code reads (D17), are not generated. Keep `.env.example` current by hand until then.
- TODO: `make seed` (F16) loads no data yet: once the app has models, put seed code that is safe to run twice in its seed script (`scripts/seed.py` or the pack's equivalent). The anonymised copy of production for staging is not generated; PostgreSQL Anonymizer and Greenmask are maintained open-source tools for it.
- TODO: the licence check and the SBOM at each release (G6) are not generated.
- TODO: the performance budgets (H10) are not checked in CI.
