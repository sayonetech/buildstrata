# Roadmap (v1)

Each step is tested before the next starts. Full QA comes at the end.

Product-owner plan (2026-12-24): 19 skills of our own remain after `architect`. Names carry no prefix inside the plugin (`buildstrata:install`, `buildstrata:discuss`), which also avoids the trademark risk of the old working name. **Build group 1 first and try it on one sample project before starting the rest.**

| Group | Skill (`buildstrata:<name>`) | What it does | Status |
|---|---|---|---|
| 0 | `architect` | Proposes the architecture from the requirements | Built; evals in `tests/architect/` |
| 1. Setup | `install` | Installs everything for the user, no questions | Built; tests in `tests/install/`; not yet run on a clean Linux or Windows machine ([#112](https://github.com/sayonetech/buildstrata/issues/112)) |
| 1. Setup | `doctor` | Checks the machine and says how to fix what is not ready; changes nothing ([#13](https://github.com/sayonetech/buildstrata/issues/13), ADR 0013) | Built; tests in `tests/doctor/` |
| 1. Setup | `bootstrap` | Runs the questionnaire, then creates the repos and their Claude setup | Built (questionnaire and generation); 21 stack packs built |
| 1. Setup | stack packs (`stack-packs/`) | A running base for each backend and web framework; format and order in ADR 0009, CI security scans and the E2E smoke in ADR 0010 | 21 built. Backend: FastAPI, NestJS, Fastify, Django, Rails, Spring Boot, Spring Boot (Kotlin), ASP.NET Core, Laravel, Go, Rust. Web: Next.js, React + Vite, Vue + Vite, Angular, Nuxt, SvelteKit. Mobile: Flutter, Expo, native iOS and Android. Other: Shopify app |
| 1. Setup | `estimate` | Reads the estimate sheet and warns on overruns; files in ADR 0012 | Built |
| 1. Setup | issues | Before the trial: security and E2E commands for every pack ([#25](https://github.com/sayonetech/buildstrata/issues/25), ADR 0010, PR #33), base images by digest ([#30](https://github.com/sayonetech/buildstrata/issues/30), ADR 0011, PR #34), official skills per language, project-only, and options filtered by earlier answers ([#11](https://github.com/sayonetech/buildstrata/issues/11), ADR 0014), preview before approval ([#15](https://github.com/sayonetech/buildstrata/issues/15)), demo mode ([#14](https://github.com/sayonetech/buildstrata/issues/14)) | Done (all merged) |
| 1. Setup | trial | Group 1 end to end on one sample project (invented data); steps in [docs/maintainers/group-1-trial.md](maintainers/group-1-trial.md) | Done: three multi-repo trials, Spring Boot + React ([#102](https://github.com/sayonetech/buildstrata/issues/102)), Django + Angular + Flutter ([#103](https://github.com/sayonetech/buildstrata/issues/103), [#105](https://github.com/sayonetech/buildstrata/issues/105)) and Go + React + Expo ([#106](https://github.com/sayonetech/buildstrata/issues/106)); fixes merged, open decisions in [#108](https://github.com/sayonetech/buildstrata/issues/108) and [#94](https://github.com/sayonetech/buildstrata/issues/94). The single-repo code review trial is still open ([#82](https://github.com/sayonetech/buildstrata/issues/82)) |
| 2. Feature | `using-buildstrata` | Tells Claude which of our skills to run at each workflow step | Built |
| 2. Feature | `research` | Research before design | Built |
| 2. Feature | `spec-template` | Our spec format | Built ([#173](https://github.com/sayonetech/buildstrata/issues/173), ADR 0049) |
| 2. Feature | `discuss` | Settles open questions before planning | Built ([#173](https://github.com/sayonetech/buildstrata/issues/173), ADR 0049) |
| 2. Feature | `api-contract` | Contract-first API handoff between repos and services (workflow step 2c); tools decided by ADR first ([ADR 0052](adr/0052-api-contract-tools.md)) | Built |
| 2. Feature | `ui-spec` | The design contract for screens | Built ([#173](https://github.com/sayonetech/buildstrata/issues/173)) |
| 2. Feature | `plan-check` | Checks the plan covers every acceptance criterion | Built ([#173](https://github.com/sayonetech/buildstrata/issues/173)) |
| 2. Feature | `chrome-verify` | Tests the feature in a real browser | Built ([#173](https://github.com/sayonetech/buildstrata/issues/173), ADR 0050) |
| 2. Feature | `archive` | Updates docs and tickets when a feature is done | Built ([#173](https://github.com/sayonetech/buildstrata/issues/173), ADR 0051) |
| 3. Tracking | `next` | Suggests the next step | To do |
| 3. Tracking | `issues` | Works with GitHub Issues, Linear or Jira | To do |
| 3. Tracking | `report` | On demand: where every phase and feature stands against the estimate, in the chat; progress % weighted by estimated hours ([#28](https://github.com/sayonetech/buildstrata/issues/28)); sends nothing ([#7](https://github.com/sayonetech/buildstrata/issues/7)). Replaces the planned `status` skill; the final name (`report` or `status`) is settled when built | To do |
| 4. House rules | `platform-conventions` | Shopify, Slack, Teams and similar | To do |
| 4. House rules | `playwright-conventions` | How browser tests are written | To do |
| 4. House rules | `integration-conventions` | Third-party services | To do |

The bootstrap also generates 7 small skills inside each project (`project-conventions`, `requirements-lifecycle`, `impact-check`, `new-adr`, `db-migration`, `release-check`, `build-feature`); we write templates for those, not plugin skills.

Every skill is built test-first (docs/contributing/writing-a-skill.md): evals in `tests/<skill>/`, a baseline run, then the skill.

## Open questions (decide with the `decide` skill)

Release, distribution and CI for Buildstrata itself are not covered by the requirements yet:

1. ~~Distribution~~ — decided: Git marketplace only, like Superpowers; machine setup is the `buildstrata:install` skill, no npm (ADR 0006).
2. ~~Versioning and release~~ — decided: release-please (ADR 0005, docs/maintainers/releasing.md).
3. **Buildstrata's own CI** — basics done (docs/maintainers/ci.md). Still open: how skills are tested (scenario runs with `claude -p` on sample PRDs, `claude plugin eval`); installer test on clean macOS / Linux / Windows runners.
4. **Pinning third parties** — marketplace entries by `url` + `sha`, and the generator versions pinned in each `stack-packs/<stack>/pack.yaml` (ADR 0009); who bumps them (Renovate?) and how an upstream break is caught before users see it.
5. **Supported platforms** — minimum versions set in ADR 0013 (accepted) (Claude Code 2.1.8, Python 3.11, git 2.31, gh 2.57.0, Node 22, in `defaults/plugins.yaml` `requirements`). Still open: Windows (`install.ps1` is mentioned in the plan, WSL only?).
6. **Upgrades** — how an existing generated project picks up newer templates and skills ("re-run or update a project" is promised in the README requirement but not specified).
7. **Governance** — done: GOVERNANCE.md, MAINTAINERS.md, issue forms, PR template, DCO (ADR 0004). Repository: `sayonetech/buildstrata`.
8. **Telemetry** — none planned; say so explicitly in the README.
9. ~~**Upstream sources**~~ — done: every item in `defaults/plugins.yaml` has an `install:` block with its upstream and licence (docs/research/2026-12-24-install-sources.md). Still open: item 62 (Teams toolkit deprecated) goes back through `decide`.
10. **I4 for more than one language** (ADR 0014) — I4 (package manager) is single-choice, but a project with a web front end and a non-Node back end needs two (pnpm and uv, say), and Flutter (pub) and Swift (SwiftPM) have no option. Its options are now filtered to the chosen languages, but the question itself is not redesigned. Also open from the same research: the Go team's `gopls mcp` (experimental) beside `gopls-lsp`; wiring `uvx library-skills@0.0.23 --claude --yes` into the FastAPI pack (item 81); Laravel Boost once a Laravel pack exists; D4 filtered by D3 (which ORMs fit MongoDB, DynamoDB, Firestore); the Astral, Gradle, Prisma and Hibernate tool-owner skills.

## Release blockers (carried from planning)

- Trademark check of the name before the first tagged release (closest: other developer tools named "Strata"). Done: the maintainer confirmed on 2026-12-31 that the name is cleared. This note records that confirmation; it is not legal advice.
- Planning material in `internal/` moves to a private repo or stays in shared drive; the public repo starts with a fresh git history after a secret scan.
- Every third-party licence checked; nothing vendored.

## Platforms

**Goal: Claude Code first, then other coding agents.** v1 is built and tested for Claude Code and Anthropic models only. After v1, Buildstrata is extended to other coding agents; which ones, and in what order, goes through the `decide` skill when v1 is done.

To keep that step cheap, while building v1:

- Logic lives in scripts and data (`questionnaire.py`, `generate.py`, `data/`, `defaults/`, `templates/`), which any agent can run. Skill text only says when to run them and how to ask.
- Generated repos keep an `AGENTS.md` next to `CLAUDE.md`, pointing to the same rules.
- Claude-only features (hooks, subagents, plugin marketplace, `AskUserQuestion`) are used where they help, and each is named in the skill that needs it, so a port knows what to replace.
- Nothing is built for another agent before v1 ships.

## Next phase (after v1)

Full templates per stack (login, roles, jobs, email); more tested stacks (.NET, Laravel, Kotlin, Vue / Nuxt, Angular, SvelteKit); existing projects; pr-review-toolkit as a second reviewer if needed; the report on a schedule and sent to Slack, email, a tracker or a sheet ([#9](https://github.com/sayonetech/buildstrata/issues/9)).
