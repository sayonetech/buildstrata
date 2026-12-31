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

`./setup` installs the dependencies. `make dev` then runs the app with hot reload on an emulator, simulator or device (copy `.env.example` to `.env` first). On the Android emulator the backend on this computer is http://10.0.2.2:8000, not localhost (`.env.example`). `make test` runs the first test.

`docs/stack-conventions.md` describes the starter. Its "Not built yet" list, when it has one, names each answer in `project-profile.yaml` that the starter does not build yet.

`.claude/settings.json` makes Claude ask before it edits the known files that configure what `make test` and `make lint` run. This narrows the gap and does not close it: ordinary test files and application code are not on that list, and `make test` runs them without asking.

## Run it locally

You need:

- [Git](https://git-scm.com/downloads)
- Nothing else by hand: `./setup` (step 2) installs mise and the tools pinned in `mise.toml`, and names any program only you can install (`.buildstrata/tools.json` lists them).

1. **Clone the repo.**

   ```sh
   git clone <this repo's URL> slotwise-mobile
   cd slotwise-mobile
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

4. **Start the app.** `make up` runs the app on this machine. Ctrl-C stops it.

   ```sh
   make up
   ```

   Windows without make: `bin\mise run dev`.

5. **Git hooks.** `./setup` installed them; this installs them again. Before each commit they format, lint and scan for secrets, and they check the commit message: [docs/git-hooks.md](docs/git-hooks.md).

   ```sh
   lefthook install
   ```

6. **Open it.**
   - `the app`: runs on a device or simulator, not in a browser (its `docs/stack-conventions.md`).

7. **Check.** These run what CI runs.

   ```sh
   make test
   make lint
   make typecheck
   ```

   Windows without make: `bin\mise run test`, `bin\mise run lint`, `bin\mise run typecheck`.

This project has other repos too: `slotwise-api` (backend), `slotwise-web` (web), `slotwise-infra` (infra), beside this one in the workspace folder. Start the backend first (`make up` in its repo): this app calls its API on port 8000.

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

## Pull request review

Claude reviews every ready pull request (`.github/workflows/claude-review.yml`). Turn it on once: install the Claude GitHub App (`/install-github-app` in Claude Code) and add the repository secret `ANTHROPIC_API_KEY`, or `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token`. Until then the review is skipped. It is not a required check: pull requests from forks get no review.

## Licences

CI's Licence check job reads each package's licence (G6: Block GPL / AGPL in client projects + SBOM at each release). GPL and AGPL fail the job; LGPL does not count. Licences the scanner cannot name are listed in the job summary: read them, because a GPL package can hide there.

## Dependency audit

On the 1st of each month `.github/workflows/dependency-audit.yml` checks every lockfile on the default branch for known vulnerabilities, with the scanners CI uses. It keeps one open issue, labelled `dependency-audit`: the next run updates it, and closes it once nothing is found. A scan that fails fails the run and leaves the issue as it is. In a public repo the issue gives only the number of findings.

- Run it now: Actions, "Dependency audit", "Run workflow". Locally: `osv-scanner scan source -r .`.
- Accept a risk: add the advisory to `osv-scanner.toml` in the folder with the lockfile, with a `reason` and an `ignoreUntil` date. CI and the audit both skip it until then.
- Also turn on Dependabot alerts (Settings, "Advanced Security"): they report new advisories sooner, privately.
- In a public repo GitHub turns the schedule off after 60 days without activity. Turn it back on in the Actions tab.

## Licence

This repo has no `LICENSE` file: the licence is the owner's decision. Add a `LICENSE` file at the repo root when it is made, and say which licence it is here.

## Not generated yet

- TODO: the config module that checks the variables in `.env.example` at startup, and a CI check that `.env.example` lists every variable the code reads (D17), are not generated. Keep `.env.example` current by hand until then.
- TODO: the seed command for local and staging data (F16) is not generated.
