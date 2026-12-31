# The Buildstrata workflow

Every feature is built from a written spec, never from a chat prompt. Specs live in the repo, so people review intent before code, and Claude always has durable context.

Buildstrata reuses [Superpowers](https://github.com/obra/superpowers) skills for brainstorming, planning, execution, TDD, debugging, verification and branch finishing, unchanged. Buildstrata skills hook in before or after them and add templates, gates and project rules. Ideas (not tools) come from spec-kit, Kiro, BMAD, OpenSpec, GSD and mattpocock/skills.

**Default rule:** every step ends by suggesting the next step and the exact command (`buildstrata:next`).

**After setup:** when step 0 finishes (bootstrap's last step), show the developer how to build a feature: the Superpowers skills in workflow order (`brainstorming`, `writing-plans`, `subagent-driven-development` with `test-driven-development`, `verification-before-completion`, `requesting-code-review`, `finishing-a-development-branch`), each with one line on what it is for and how to start it, and which Buildstrata skills join each step (table below). The same guide goes into each generated repo's README and the `build-feature` project skill, so it is there after the session ends.

## Steps

| # | Base step | Buildstrata adds | Skill / agents | Output | Gate |
|---|---|---|---|---|---|
| 0 | One-time setup | Machine install skill (no questions), requirements and estimate intake, questionnaire with PRD follow-ups, architecture proposal, profile, repo generation | `install`, `bootstrap`, `architect`, `estimate`, `issues` | `project-profile.yaml`, CLAUDE.md, `.claude/`, `docs/requirements/`, `docs/estimation/`, `docs/adr/`, ROADMAP.md | Tech lead approves the profile |
| 1 | `using-superpowers` (SessionStart) | Second SessionStart hook injects `using-buildstrata`: which add-on fires at which step | `using-buildstrata` | - | - |
| 2 | `brainstorming` | Research for new areas; spec template: requirement id, exact copy, states, roles, numbered acceptance criteria (EARS / Given-When-Then), compliance notes, eval plan for AI, added to the same spec before approval ([ADR 0049](adr/0049-feature-spec-format.md)) | `research`, `spec-template`, architect + spec-shape-reviewer agents | `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md` | Human approves the spec |
| 2a | - | **Discuss**: list the gray areas, ask clickable questions until each has a decision | `discuss` | The spec itself: each `Open:` line replaced by its answer (no separate decisions file) | Every gray area answered, before the spec is approved |
| 2b | - | **UI spec** (screens only): layout, components, states, spacing, copy, accessibility, checked against the design source | `ui-spec`, ui-design-reviewer | `...-ui-spec.md` | Designer or tech lead approves |
| 2c | - | **API contract and handoff** (features that add or change an API another repo or service calls): write the contract change, get it approved, then hand it off: the contract version, a mock server, generated clients and a short changelog. Backend, web and mobile then build in parallel against it | `api-contract`, api-contract-checker | The contract file in its owner repo (`openapi.yaml` for REST), changelog entry | Backend owner and each consumer approve |
| 3 | `writing-plans` | Plan covers every acceptance criterion with a verify step; fits the phase's hours; tasks become tracker issues; a changed requirement stops for a new estimate | `plan-check`, `estimate`, `issues` | `docs/superpowers/plans/YYYY-MM-DD-<feature>.md` | Automatic check |
| 4 | `using-git-worktrees` + `subagent-driven-development` | Project agents and conventions skills per task | project agents | Code + tests, commit per task | Tests green |
| 5 | `test-driven-development`, `systematic-debugging` | Coverage targets and TDD scope from the profile (H1, H2) | - | Tests | Per H1 |
| 6 | `verification-before-completion` | Acceptance-criteria tracing, impact check, browser walkthrough per role at desktop and phone widths, security / tenant / a11y checks, AI evals; passed flows become Playwright tests; failures become bug issues; screenshots stay out of git ([ADR 0050](adr/0050-chrome-verify-uses-playwright.md)) | `chrome-verify`, acceptance-criteria-tracer, test-author | `docs/superpowers/verification/YYYY-MM-DD-<feature>.md` | All criteria pass |
| 7 | `requesting-code-review` | Draft PR, AI review, every finding fixed, then human review (H8). PR body: Summary, Evidence, Merge danger (H9) | code-reviewer agent | PR | Per H8 |
| 8 | `finishing-a-development-branch` | Before finishing: fold the passed criteria into one living doc per capability ([ADR 0051](adr/0051-living-docs-per-capability.md)), update docs (K1), close issues, log hours; optional retro | `archive`, retro | `docs/system/`, CHANGELOG | A human merges |
| all | - | Project report on demand (M): phases, tasks and hours against the current estimate, blockers and the next step, in the chat; nothing is sent anywhere | `report` | Report in the chat | - |
| all | - | Next step and exact command, from STATE.md and open gates | `next` | STATE.md | - |

**API contract and handoff (step 2c)**, the rules:

1. **Contract first.** No backend, web or mobile code for an API change before its contract is approved.
2. **One owner.** The repo or service that serves the API owns its contract. Consumers never edit it; they ask for a change.
3. **Handoff package.** Each approved version gives consumers a mock server, generated typed clients and a changelog entry, so they do not wait for the backend.
4. **Both sides checked in CI.** The server is checked against the contract (H6); each consumer's calls are checked against it (api-contract-checker); a breaking change fails unless the version is bumped and consumers are told (D15).
5. **One feature, many repos.** The feature spec names every repo it touches, and the plan orders the work: contract, then server and consumers in parallel, then an end-to-end check.

Tools ([ADR 0052](adr/0052-api-contract-tools.md)): Prism for the mock server; one client generator per consumer stack (orval for TypeScript, swagger_parser for Flutter, Swift OpenAPI Generator, openapi-generator for Kotlin); oasdiff for the breaking-change check. The contract lives in its owner repo, tagged per approved version; consumers keep a pinned copy with a lock entry. Contract tests stay as H6 chooses.

**Lite track** (bug fixes and small changes, one module, under about a day): short brainstorm (a short spec, still in `docs/superpowers/specs/`; the PR description links it) → short plan → TDD → verification (+ browser check for UI) → finish.

## How it hooks in without editing Superpowers

1. A SessionStart hook adds `using-buildstrata` next to `using-superpowers`.
2. The generated CLAUDE.md says which Buildstrata skill runs before or after each Superpowers skill.
3. Buildstrata writes into Superpowers' own folders (`docs/superpowers/specs`, `plans`) and adds siblings (`research`, `verification`).
4. A Stop hook runs `buildstrata:next`, so a next step is always suggested.

## Generated repo layout

```
CLAUDE.md (+ AGENTS.md, a one-line pointer to it)
.claude/{settings.json (permissions and hooks only), agents/, skills/ (this project's conventions)}
project-profile.yaml
docs/superpowers/{specs,plans,research,verification}/
docs/requirements/{todo,in-progress,completed}/
docs/system/  docs/adr/  docs/architecture.md  docs/estimation/
STATE.md  ROADMAP.md
```

No plugin list and no `.mcp.json` in generated repos: the `install` skill installs plugins and MCP servers at user level, and the language and framework ones with Claude Code's `local` scope for each repo (ADR 0014): the repo's untracked `.claude/settings.local.json` (listed in `.git/info/exclude`) and the user's `~/.claude.json`, never a committed file.
