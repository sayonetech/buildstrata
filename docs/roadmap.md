# Roadmap (v1)

Each step is tested before the next starts. Full QA comes at the end.

| Step | Scope | Status |
|---|---|---|
| 1. Plan | Spec and plan; repo with licence and contributor files; sample PRD and estimate (invented data) in `examples/`; stack pack format | **In progress**: repo, licence, contributor files, data files done |
| 2. Core skill | Questionnaire (`bootstrap`), requirements reading, PRD follow-ups, estimate intake (`estimate`), load questions, setup skill, README | `architect` drafted; rest to do |
| 3. Repo generation | CLAUDE.md, docs, ADRs, hooks; architect wired into the questionnaire; same running base for 7 backends + React/Vite and Next.js | To do |
| 4. Mobile, infra, CI/CD | Flutter and React Native starters, Terraform on AWS, pipelines | To do |
| 5. Workflow skills | `using-buildstrata`, `research`, `spec-template`, `discuss`, `ui-spec`, `plan-check`, `chrome-verify`, `archive`, `next`, `status`, `report` | To do |
| 6. Integrations | `issues` (GitHub, Linear, Jira); platform conventions (Shopify, Slack, Teams, extensions, WordPress, CRM, Atlassian) | To do |
| 7. Full QA | From an empty folder on three sample projects (web, mobile, Shopify); every stack generates, starts, passes its first test and CI; installer on a clean machine | To do |
| 8. Release | Fix, re-run, privacy and licence check, publish | To do |

## Open questions (decide with the `decide` skill)

Release, distribution and CI for Buildstrata itself are not covered by the requirements yet:

1. ~~Distribution~~ — decided: Git marketplace only, like Superpowers; machine setup is the `buildstrata:setup` skill, no npm (ADR 0006).
2. ~~Versioning and release~~ — decided: release-please (ADR 0005, docs/maintainers/releasing.md).
3. **Buildstrata's own CI** — basics done (docs/maintainers/ci.md). Still open: how skills are tested (scenario runs with `claude -p` on sample PRDs, `claude plugin eval`); generator smoke tests per stack pack; installer test on clean macOS / Linux / Windows runners.
4. **Pinning third parties** — marketplace entries by `url` + `sha`; who bumps them (Renovate?) and how an upstream break is caught before users see it.
5. **Supported platforms** — minimum Claude Code version; Windows (`install.ps1` is mentioned in the plan, WSL only?); Node 22+ as a hard requirement.
6. **Upgrades** — how an existing generated project picks up newer templates and skills ("re-run or update a project" is promised in the README requirement but not specified).
7. **Governance** — done: GOVERNANCE.md, MAINTAINERS.md, issue forms, PR template, DCO (ADR 0004). Repository: `sayonetech/buildstrata`.
8. **Telemetry** — none planned; say so explicitly in the README.
9. **Upstream sources** — several entries in `defaults/plugins.yaml` say "installed" or "community" without an upstream URL and licence; each needs one before release.

## Release blockers (carried from planning)

- Trademark check of the name by a lawyer before the first tagged release (closest: other developer tools named "Strata"). The repository is already public.
- Planning material in `internal/` moves to a private repo or stays in shared drive; the public repo starts with a fresh git history after a secret scan.
- Every third-party licence checked; nothing vendored.

## Next phase (after v1)

Full templates per stack (login, roles, jobs, email); more tested stacks (.NET, Laravel, Kotlin, Vue / Nuxt, Angular, SvelteKit); existing projects; pr-review-toolkit as a second reviewer if needed.
