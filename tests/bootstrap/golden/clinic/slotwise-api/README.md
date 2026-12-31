# SlotWise

Appointment booking for a chain of 12 small clinics: patients book on a web portal or mobile app, front desk and doctors use a staff dashboard.

`CLAUDE.md` holds the rules for people and coding agents working in this repo. `ROADMAP.md` has the phases and `STATE.md` says where the project is.

## Getting started

Set the repo up once after cloning, with the command for your system:

```
macOS, Linux, WSL:  ./setup        (or make setup)
Windows:            .\setup.cmd    (PowerShell or Command Prompt)
```

It installs mise into your home folder (a pinned version, checked against its SHA-256; no admin rights, nothing in your shell's files), then the tools pinned in `mise.toml`, this repo's dependencies, `.env` from `.env.example` when there is none, the git hooks, and checks the programs (`.buildstrata/tools.json` lists them). What only you can install, such as Docker, it names with the command or link. `make setup` then also installs the Claude Code plugins the workflow uses; if Claude Code or Buildstrata is missing, it prints the commands that install them. Safe to run again.

Every command in this README also runs without make: `bin/mise run test` (Windows: `bin\mise run test`), and `bin/mise tasks` lists them.

Before the first pull request, put the real owner in `CODEOWNERS` (it names a placeholder): Buildstrata does not know your GitHub users or teams.

## Start the app

`./setup` installs the dependencies. `make dev` then runs the app, which answers on http://localhost:8000/healthz. `make test` runs the first test. `make seed` loads the seed data.

`docs/stack-conventions.md` describes the starter. Its "Not built yet" list, when it has one, names each answer in `project-profile.yaml` that the starter does not build yet.

`.claude/settings.json` makes Claude ask before it edits the known files that configure what `make test` and `make lint` run. This narrows the gap and does not close it: ordinary test files and application code are not on that list, and `make test` runs them without asking.

## Run it locally

You need:

- [Git](https://git-scm.com/downloads)
- [Docker Desktop](https://docs.docker.com/get-started/get-docker/) (on Linux, Docker Engine with its Compose plugin)
- Nothing else by hand: `./setup` (step 2) installs mise and the tools pinned in `mise.toml`, and names any program only you can install (`.buildstrata/tools.json` lists them).

1. **Clone the repo.**

   ```sh
   git clone <this repo's URL> slotwise-api
   cd slotwise-api
   ```

2. **Install the tools and dependencies.** `./setup` installs the pinned tools and each app's dependencies, creates each `.env` (next step) and installs the git hooks, then checks for the programs only you can install. Run it again at any time: it changes nothing that is already set up.

   ```sh
   ./setup
   ```

   Windows: `.\setup.cmd`.

3. **Settings.** `./setup` already copied each `.env.example` to `.env` where there was none (it never overwrites one). To start again from the example:

   ```sh
   cp .env.example .env
   ```

   Windows: `copy .env.example .env`.

   Then fill in the empty values for the services you use: the comment above each says what it is. `.env` is never committed.

4. **Start everything.** `make up` starts db, cache, mailpit and the app in Docker: the app waits for the services, installs, applies its migrations and starts with live reload. Ctrl-C stops them.

   ```sh
   make up
   ```

   Windows without make: `docker compose up --build`.

5. **Database.** `make migrate` applies the migrations (`make up` already did, at start: run it again after pulling new ones); `make seed` loads the seed data (safe to run twice). They run on this machine, against the database in `.env`.

   ```sh
   make migrate
   make seed
   ```

   Windows without make: `bin\mise run migrate`, `bin\mise run seed`.

6. **Git hooks.** `./setup` installed them; this installs them again. Before each commit they format, lint and scan for secrets, and they check the commit message: [docs/git-hooks.md](docs/git-hooks.md).

   ```sh
   lefthook install
   ```

7. **Open it.**
   - The API: http://localhost:8000/api/v1/docs shows its docs; http://localhost:8000/healthz answers when it runs.
   - Mailpit, the mail the apps send: http://localhost:8025

8. **Check.** These run what CI runs.

   ```sh
   make test
   make lint
   make typecheck
   ```

   Windows without make: `bin\mise run test`, `bin\mise run lint`, `bin\mise run typecheck`.

Logs, stopping, a clean restart and running the apps outside Docker: [docs/docker.md](docs/docker.md).

This project has other repos too: `slotwise-web` (web), `slotwise-mobile` (mobile), `slotwise-infra` (infra), beside this one in the workspace folder. Start this one first: the web and mobile apps call its API on port 8000.

## Base images

The Dockerfile pins each base image by digest (`image:tag@sha256:...`), so every build uses the same image. A new build of the same tag, such as a security fix, reaches this repo only when the digest moves.
Renovate raises that as one weekly PR, "docker base image digests", which merges on its own once CI is green.
To bump one by hand, `docker buildx imagetools inspect <image:tag>` prints the digest to use (its first `Digest:` line, which covers every platform).

## How we build a feature

Every feature follows the same steps. Each step is a Superpowers skill; start it by describing the work to Claude, or type `/` and its name. `.claude/skills/build-feature` lists the same steps with this project's rules.

1. `superpowers:brainstorming`: turns the idea into a spec you approve, saved in `docs/superpowers/specs/`. `buildstrata:spec-template` adds the acceptance criteria and the other spec sections to it, and `buildstrata:discuss` settles its open points with you, before you approve. A feature with screens also gets a UI spec from `buildstrata:ui-spec` (each screen's design source, layout and states). A change to an API another repo calls starts with its contract: `buildstrata:api-contract` writes it, gets it approved and hands callers a mock and generated clients (`CLAUDE.md`, "API contract"). A feature in an area the project has not worked in starts with `buildstrata:research`: a dated note with sources that the spec links.
2. `superpowers:writing-plans`: turns the approved spec into a plan with one small task per step, saved in `docs/superpowers/plans/`. `buildstrata:plan-check` checks that every acceptance criterion has a task and a test before anything is built, and `buildstrata:estimate` checks the plan's hours against what is left of the phase.
3. `superpowers:subagent-driven-development`: carries out the plan task by task in a git worktree, one commit per task, with `superpowers:test-driven-development` for the tests. The project agents in `.claude/agents/` do the work.
4. `superpowers:verification-before-completion`: proves each acceptance criterion with evidence before anything is called done, saved in `docs/superpowers/verification/`. For screens, `buildstrata:chrome-verify` walks each criterion in the browser as each role, at desktop and phone widths.
5. `superpowers:requesting-code-review`: has the change reviewed before it merges: a draft PR, an AI review, every finding fixed, then a person's review as the review rule in `CLAUDE.md` says.
6. `superpowers:finishing-a-development-branch`: merges or closes the branch and cleans up. Before it, `buildstrata:archive` folds the feature's passed criteria into `docs/system/`, the docs that say how the product behaves now.

In this repo, `/build-feature` walks these steps in order, and the project skills in `.claude/skills/` join them: `requirements-lifecycle` (a requirement's status), `impact-check` (what a change touches), `project-conventions` and `new-adr` (while building), `db-migration` (database changes, in the repo that holds the backend) and `release-check` (before a release).

Bug fixes and small changes (one module, under about a day) take the lite track: a short brainstorm (a short spec, still in `docs/superpowers/specs/`; the PR description links it), a short plan, tests, verification, then finish.

## Project documents

- `docs/REQUIREMENTS.md`: requirements by ID, with their status. The documents the project started from are in `docs/requirements/source/`.
- `docs/adr/`: architecture decisions, one numbered file each.
- `docs/system/`: how the system works now.
- `docs/estimation/`: the estimate and the log of changes to it.
- `docs/superpowers/`: specs, plans, research and verification notes for each feature.
- `project-profile.yaml`: the answers this repo was generated from.

## Deploy

`docs/deploy.md` says how a change reaches each environment and lists what to set up once before the first deploy; until then the deploy jobs are skipped. Day to day: `docs/runbooks/deploy.md` and `docs/runbooks/rollback.md`.

## Pull request review

Claude reviews every ready pull request (`.github/workflows/claude-review.yml`). Turn it on once: install the Claude GitHub App (`/install-github-app` in Claude Code) and add the repository secret `ANTHROPIC_API_KEY`, or `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token`. Until then the review is skipped. It is not a required check: pull requests from forks get no review.

## Licences

CI's Licence check job reads each package's licence (G6: Block GPL / AGPL in client projects + SBOM at each release). GPL and AGPL fail the job; LGPL does not count. Licences the scanner cannot name are listed in the job summary: read them, because a GPL package can hide there. Each release gets `sbom.cdx.json`, a CycloneDX list of every package.

## Performance budgets

H10: API p95 under 500 ms, Lighthouse 90+ on key pages, JS bundle size limit in CI. Here, in the API, the p95 budget applies; the Lighthouse and bundle budgets are the web app's.
- After each deploy to staging, k6 runs `perf/api-p95.js` against `APP_URL` and fails when the p95 passes 500 ms. Add the routes that matter to it.

## Dependency audit

On the 1st of each month `.github/workflows/dependency-audit.yml` checks every lockfile on the default branch for known vulnerabilities, with the scanners CI uses. It keeps one open issue, labelled `dependency-audit`: the next run updates it, and closes it once nothing is found. A scan that fails fails the run and leaves the issue as it is. In a public repo the issue gives only the number of findings.

- Run it now: Actions, "Dependency audit", "Run workflow". Locally: `osv-scanner scan source -r .`.
- Accept a risk: add the advisory to `osv-scanner.toml` in the folder with the lockfile, with a `reason` and an `ignoreUntil` date. CI and the audit both skip it until then.
- Also turn on Dependabot alerts (Settings, "Advanced Security"): they report new advisories sooner, privately.
- In a public repo GitHub turns the schedule off after 60 days without activity. Turn it back on in the Actions tab.

## Licence

This repo has no `LICENSE` file: the licence is the owner's decision. Add a `LICENSE` file at the repo root when it is made, and say which licence it is here.

## Not generated yet

- TODO: a CI check that `.env.example` lists every variable the code reads (D17) is not generated. `app/settings.py` checks the values at startup; keep `.env.example` in step with it by hand until then.
- TODO: `make seed` (F16) loads no data yet: once the app has models, put seed code that is safe to run twice in `scripts/seed.py`. The anonymised copy of production for staging is not generated; PostgreSQL Anonymizer and Greenmask are maintained open-source tools for it.
