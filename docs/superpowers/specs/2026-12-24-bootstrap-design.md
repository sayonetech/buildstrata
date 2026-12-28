# buildstrata:bootstrap: design

Status: approved approach (mixed generation), 2026-12-24. Requirements: 12, 16, 18, 21 and 22 of the internal requirements doc; `docs/workflow.md` step 0; `docs/roadmap.md` group 1.

## Intent

A developer creates an empty folder, starts Claude Code there and runs `/buildstrata:bootstrap`. About an hour later the project has an approved `project-profile.yaml` and one or more git repos that all start the same way: the same Claude setup, docs, ADRs, hooks and CI, fitted to the answers. Good habits then carry from one project to the next, because they live in the generator, not in people's memory.

## Goals

1. Ask only what the project needs: skip sections whose gate is off, skip what the PRD, the architect or the house defaults already answered, and add up to 10 follow-up questions the PRD raises (R5).
2. Save every answer in `project-profile.yaml` in the format `buildstrata:architect` already writes (`skills/architect/references/output.md`): exact option text and a `source` for each answer.
3. Generate nothing until the profile is approved.
4. Generate "our layer" in every repo, the same way every time, from the approved profile.
5. Safe to re-run: resume an unfinished questionnaire, and regenerate without destroying human edits.

## Non-goals (v1)

- Starting the application itself (framework skeleton, health check, first test). That is the stack packs' job (`stack-packs/`, a separate roadmap item). Bootstrap calls a stack pack when one exists for the chosen stack; until then the repo gets our layer and a "start the app by hand" note in its README.
- Reading the estimate sheet in depth, and overrun warnings. That is `buildstrata:estimate` (separate roadmap item). Bootstrap only requires the estimate (R6) to exist and records where it is.
- Existing projects. v1 is for new projects only.
- Creating remote repositories, tracker projects or Slack schedules without asking.

## Anti-goals (a failure even if it works)

- Answering a question for the person, or saving free text where an option exists.
- Favouring a stack: no default for any id in `no_default`.
- Generated files that differ between two runs on the same approved profile (apart from the prose parts, which are marked).
- Overwriting a file a human changed.
- Anything private in the templates (the privacy check applies to `templates/` too).

## Constraints

- AskUserQuestion works only in the main conversation, with at most 4 questions per screen and 2-4 options per question. "Other" is added automatically. Without the tool, print a numbered list and wait (same rule as `architect`).
- Option text is copied from `data/questionnaire.yaml`, never paraphrased. Defaults come only from `defaults/house-defaults.yaml`.
- Scripts are standard-library Python 3, like the installer, except that reading YAML needs PyYAML. When PyYAML is missing, the skill says how to install it and stops (the profile and questionnaire are YAML).
- Generated repos hold no plugin list and no `.mcp.json`. Plugins and MCP servers are installed for the user by `buildstrata:install`.
- `.claude/settings.json` in generated repos holds permissions and hooks only.

## Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| A. A script renders every generated file from templates | Identical and testable, but PRD-specific text (what the product is, why each ADR was decided) reads like a form | Not chosen |
| B. Claude writes every file by following the skill | Flexible, but drifts between runs and cannot be tested; defeats "the same way every time" | Not chosen |
| C. Mixed: a script renders the fixed files, Claude writes only the prose that depends on the PRD | Fixed parts identical and tested; prose fitted to the project; prose is limited to marked slots | **Chosen by the project owner** |

The questionnaire follows the same split: a script decides which questions are due next (deterministic, tested); Claude asks them, reads the PRD and writes the follow-ups.

## Design

### Parts

| Part | Path | What it does |
|---|---|---|
| Skill | `skills/bootstrap/SKILL.md` + `references/` | The flow below; how to ask; when to call `architect`, `install`, a stack pack |
| Conditions | `data/questionnaire.yaml`, new field `ask_if` per question | Machine-readable form of `ask_when` (grammar below). `ask_when` stays as the human wording |
| Questionnaire engine | `skills/bootstrap/scripts/questionnaire.py` | `next` (the next screen of due questions), `check` (validate a profile; `--ready`, and any approved profile, adds: no unconfirmed pre-fill, nothing still due), `summary` (what was answered how). It does not write house defaults: B11 values are written by Claude from `house-defaults.yaml` with its `b11_fitting` rules, the same way `architect` Step 8 does, so there is one way of writing them |
| Templates | `templates/` | The fixed files of our layer, rendered per repo |
| Generator | `skills/bootstrap/scripts/generate.py` | Renders `templates/` from the approved profile into each repo; writes a manifest; never overwrites a changed file |
| Checks | `scripts/check.py` | Every question has a valid `ask_if`; every template placeholder names a known profile id |

### The `ask_if` grammar

Same as the installer's `when` (`skills/install/scripts/install.py`), extended:

- `always`, `never` (for "Default, not asked": the default is written, the question is shown only in the final summary).
- Clauses `QID = value`, `QID != value`, `QID includes value`, `QID set` (answered with anything), joined by ` or ` and ` and ` (`and` binds tighter). Values match by case-insensitive prefix, as in the installer. An unanswered question makes every clause on it false, `!=` included, so a question behind an unanswered gate waits until the gate is answered.
- **B11 is always offered** (decided by the project owner, 2026-12-24): its `ask_when` changes from "B10 = Accept" to "Always, after the architecture step", so a project that skips or discards the architect can still take the house defaults instead of about 40 questions in N, H, I and J. Option text is unchanged.
- Two flags carried from the human wording, not part of the condition: `skip_if_architecture: true` ("skipped if the architecture is accepted (B10)") and `b11_default: true` ("house default if B11 = Yes").
- Notes in brackets such as "(filtered by D1)" or "(options shortlisted by A9 countries)" stay in `ask_when` and in the skill's guidance; they change which options are shown first, not whether the question is asked.

A question is due when: its `ask_if` is true; it has no answer in the profile; it is not skipped by `skip_if_architecture` (B10 = Accept) or `b11_default` (B11 = Yes, in which case the default is written with `source: default`). I5 and H8 are never defaulted (existing rule in `house-defaults.yaml`).

### Workspace and repos

The folder bootstrap starts in is the **workspace**. It holds the source requirements, `project-profile.yaml`, the architect's `docs/architecture.md` and ADRs, and the generated repos as subfolders (`<slug>-api/`, `<slug>-web/`, ... or one `<slug>/` for a monorepo). The workspace is not a git repo by default.

- The workspace's `project-profile.yaml` is the source of truth. Each repo gets a copy with a header comment: generated from the workspace; change the workspace copy and re-run bootstrap. A re-run reads only the workspace copy.
- The final message tells the team to keep the workspace (or make it a private repo of its own) because re-runs and updates start there.
- The empty-folder check (step 1) allows the files bootstrap itself writes and a `docs/requirements/` folder.

### What a generated repo needs on a machine

A generated repo assumes Buildstrata is installed for the user (requirement 22: each developer runs the one install command per machine). It still works without it, minus the Buildstrata skills:

- **Hook scripts are copied into the repo** (`.claude/hooks/`), so J2 hooks work for every teammate whatever their plugin versions. They run the commands from the stack pack; without a stack pack, the format and lint hooks are rendered but exit 0 with a one-line "set the format command in .claude/hooks/commands.sh" note. The secret-blocking hook needs no stack and always works.
- **`make setup`** runs the stack setup, `lefthook install`, then finds the installer through `claude plugin list --json` (`installPath` of `buildstrata@buildstrata`) and runs it with `--profile project-profile.yaml`. If Claude Code or the plugin is missing it prints the two install commands and carries on.


1. **Start or resume.** Read `project-profile.yaml` in the current folder. If `status: approved`, go to step 9. If a draft exists, say how far it got and continue. If the folder holds other files that are not requirements or Buildstrata output, stop and say bootstrap needs an empty project folder.
2. **Requirements (section R).** R1, then R2 (the documents are copied into `docs/requirements/source/` of the workspace). R1 "No, write them now" hands over to `grill-me` / `to-prd` when installed, else Claude writes a short PRD with the person first. R6: the estimate is required; without it, stop and say so (requirement 13).
3. **Pre-fill (R3).** Claude reads the PRD and proposes answers for any question the PRD settles. Each is saved with `source: prd` and a `quote` (the sentence used), and shown for confirmation on the same screens as the questions, marked "(from the PRD)".
4. **Follow-ups (R5).** Claude lists what the PRD raises that no question covers, is vague, or contradicts itself, and asks up to 10, most important first, in the same clickable style, each naming its PRD section. Answers go to `extra_questions: [{question, answer, prd_ref}]`. Anything beyond 10 is saved as an open question for the first spec.
5. **Facts and architecture (A, B7-B12).** Ask what `questionnaire.py next` returns for section A. At B7 = Yes, run `buildstrata:architect` in the same conversation (it asks A18-A22, B8-B12, B10 and B11 itself and writes its answers). B7 = No asks section B normally. Then, if B11 is still unanswered (B7 = No, or the proposal was discarded), ask B11 with "Yes, use the defaults" first, marked (Recommended).
6. **The rest.** Loop: `questionnaire.py next` → ask the screen → save answers → repeat, until nothing is due. Sections come in questionnaire order; the engine never returns more than 4 questions and never mixes sections on one screen.
7. **Summary.** Show what was answered, by source (you / PRD / architect / house default), including the "Default, not asked" values, and let the person change any of them.
8. **Approval.** Ask: "Approve this profile and generate the repos?" with "Approve and generate (I am the tech lead)" and "Not yet: save the draft". Approve writes `status: approved`, `approved_by` (the name typed, or the git user name) and `approved_at`, and changes the status of the architect's ADRs in the workspace from `Proposed` to `Accepted`. Not yet stops; re-running bootstrap resumes at this step.
9. **Generate.** Run `generate.py`, then write the prose slots, then commit (step "Generation" below).
10. **Install.** Run `buildstrata:install` with the profile, so the tools this project switches on are on the machine.
11. **Finish.** List the repos and what each holds, what was left by hand (no stack pack yet, manual install steps), and the next step: `/buildstrata:...` for the first feature (named once group 2 exists; until then "start the first feature with superpowers:brainstorming"). Then show the feature workflow guide from `docs/workflow.md` ("After setup"): the Superpowers skills in order, one line each on what it is for and how to start it, and the Buildstrata skills that join each step (only those built so far). The generated README has the same guide under "How we build a feature". The finish message names only skills that are built; the README guide also lists planned ones, marked "when installed". Last, when F6 is GitHub, offer to create the repos that have no `origin` remote on GitHub; they are created only if the person says yes.

### Profile additions

On top of the architect's format:

```yaml
status: draft | approved
approved_by: null
approved_at: null
project: {name: "<A1>", slug: "<kebab-case of A1>"}
answers:
  R2: {value: "docs/requirements/source/prd.pdf", source: user}
  D3: {value: "PostgreSQL", source: prd, quote: "The system stores orders in a relational database"}
extra_questions:
  - {question: "...", answer: "...", prd_ref: "4.2 Offline billing"}
open_questions: ["..."]          # follow-ups past the 10th, for the first spec
repos:                           # derived at approval, editable before it
  - {name: "<slug>-api", kind: backend, stack: "<D1/D2 option>", path: "<slug>-api"}
  - {name: "<slug>-web", kind: web, stack: "<C2 option>", path: "<slug>-web"}
```

`repos` is derived from B2 and the gates: monorepo gives one repo with `apps/<kind>` folders; multi-repo gives one repo per part present (backend, web if C1, mobile if E1, infra if F1 is not "Manual (console)"); hybrid gives one apps repo plus infra. The person sees the list in the summary (step 7).

### Generation

`generate.py --profile project-profile.yaml --out .` does, for each entry in `repos`:

1. Create the folder, `git init` on `main`, and render the templates for its kind. Template files use `{{ID}}`/`{{project.name}}` placeholders and `{{#if ID = value}}...{{/if}}` blocks with the `ask_if` grammar; nothing else (no template engine dependency).
2. Copy `project-profile.yaml` and the workspace's `docs/requirements/` into the repo.
3. Write `.buildstrata/manifest.json`: each generated file with the SHA-256 of what was rendered.
4. Report the prose slots it left empty: each slot is `<!-- buildstrata:prose <slot>: <brief> -->`, a body, then `<!-- /buildstrata:prose -->`, and the brief says what goes there.

`generate.py` only runs `git init`; it never commits. Then Claude fills each reported prose slot (and only those), using the PRD, the estimate and the profile, and the skill makes the first commit, `chore: bootstrap from buildstrata`, in each repo that has no commit yet. On a re-run the skill commits nothing; the person reviews the changes and commits.

On a re-run, for each file: unchanged since the manifest → re-render; changed by a human → leave it and write `<file>.buildstrata-new` next to it, listed in the report; missing → render. Prose slots already filled are kept. A file the new answers no longer produce is reported as stale and never deleted. Requirements and workspace ADRs are copied into each repo on the first run only (the repo moves requirements between status folders, and a second copy would undo that), so one added to the workspace later needs a manual copy. The skill tells the person what to do with each kept, new and stale file.

**Where part-specific files go** (decided with the product team, 2026-12-24). Templates come from `templates/common/` (every repo), `templates/holds/<kind>/` (the root of every repo that holds that part: a `kind: <kind>` repo, or a `kind: apps` repo whose parts include it) and `templates/adr/` (`docs/adr/`, only when the workspace has no ADRs of its own). With several repos:

- **E2E** (N2 "E2E (Playwright) smoke") lives in the web repo: `templates/holds/web/.github/workflows/e2e.yml`. A single repo or a monorepo gets it at its root. With no web part there is no full-stack E2E job.
- **Compose** (the full-stack `docker-compose.yml`) lives in the backend repo; a single repo or a monorepo has it at its root. No Compose template exists yet (it comes with the stack packs, see the Later table in the plan); when it does, it goes in `templates/holds/backend/`, next to the `db-migration` skill. Every `repos` list bootstrap derives has a backend part, so "no backend repo" only happens when a person removes it from `repos`. Then Compose goes in the first repo listed; `generate.py` does not do that today, and the Compose work must add it.

What "our layer" contains (v1), by template folder:

| Template | Rendered from | Notes |
|---|---|---|
| `CLAUDE.md` (+ `AGENTS.md`, a one-line pointer file to it) | J7 style; product, stack, commands, test and review rules, tracker (I5), estimate rule (M6), workflow mode (J5) | Thin constitution by default; prose slot for "what the product is and who it is for" |
| `.claude/settings.json` | J1 permissions, J2 hooks | Permissions and hooks only |
| `.claude/agents/*.md` | J3 and `agents/catalog.yaml` (`generated_when`, model per J6) | One short file per agent: frontmatter (name, description with its trigger, tools, model) and a body built from the catalog's `role`, pointing at this repo's CLAUDE.md and conventions skill. Richer prompts per agent come later, one tested change at a time |
| `.claude/skills/<7 project skills>/SKILL.md` | `project-conventions`, `requirements-lifecycle`, `impact-check`, `new-adr`, `db-migration` (only with D3), `release-check`, `build-feature` | Templates, not plugin skills. v1 scope per skill is in the table below |
| `docs/` tree | `docs/workflow.md` layout: `superpowers/{specs,plans,research,verification}`, `requirements/{todo,in-progress,completed}`, `system/`, `adr/`, `estimation/`, K1 documents | `.gitkeep` where empty |
| `docs/adr/0001-...` | One per major choice: architecture style, stack, database, auth, hosting, CI/CD, and each extra question that decided something | Skeleton rendered (title, status Accepted dated with the profile's approval day, decision, options considered): the profile is approved before generation, so the decisions it records are accepted. Prose slot for context and consequences. If `architect` already wrote ADRs in the workspace (`docs/adr/*.md`), copy those instead of re-rendering the same decisions; ADRs set aside in `docs/adr/superseded/` are not copied |
| `ROADMAP.md`, `STATE.md` | R4, R6/R7 (phases and dates), M1 | Prose slot for phases from the estimate |
| CI | N1 (GitHub Actions only in v1; other platforms get a TODO note), N2 jobs | Stack commands come from the stack pack; without one, the job runs placeholder steps that fail with "set this up" |
| Pre-commit | I9 (Lefthook in v1; others get a note) | Format, lint, secret scan |
| `.github/` | PR template (H9, H11 definition of done), issue templates for I5 = GitHub Issues | |
| `README.md`, `CONTRIBUTING.md`, `Makefile` | K5 (one setup command: `make setup`, see above) | No LICENSE file: no question asks for one, and a client project's licence is the client's call. The README says where to add it |
| `docs/requirements/` | copy of the workspace requirements, next to `project-profile.yaml` | |

The 7 project skills in v1 are short (under about 60 lines each), fitted from the profile, and each does one job. Where a group-2 plugin skill will later do the work, the project skill only holds this project's facts and points to it.

| Project skill | v1 job |
|---|---|
| `project-conventions` | This repo's stack, folder rules, commands, naming, test and review rules (from the profile and the stack pack) |
| `requirements-lifecycle` | Move a requirement through `docs/requirements/{todo,in-progress,completed}`; a changed requirement needs a new estimate (M6) |
| `impact-check` | Before a change: list callers, tests and docs it touches (grep; no code-intelligence MCP since ADR 0035) |
| `new-adr` | Write the next numbered ADR in the house format |
| `db-migration` | Expand-then-contract migrations, backup before deploy (N6, N8); only when D3 is set |
| `release-check` | The release checklist from N4, N7 and H11 |
| `build-feature` | The order of steps from docs/workflow.md for this repo's J5 mode, naming the Superpowers skill for each step |

Each is checked with the `writing-skills` pressure test on one scenario before PR 2 is done; deeper evals come with group 2.

### Testing

- `questionnaire.py`: unit tests on a fixture questionnaire and on the real one (every `ask_if` parses; the B11 and B10 skips; I5/H8 never defaulted; no `no_default` id ever defaulted; screens never exceed 4 questions).
- `generate.py`: golden-file tests: a fixture profile renders to a committed expected tree; a re-run after a human edit leaves the file and writes `.buildstrata-new`; manifest round trip; idempotence (two runs, same bytes).
- Skill: evals in `tests/bootstrap/` with sample PRDs and estimates (invented data), run as `claude -p` scenarios: a baseline without the skill first, then with it (docs/contributing/writing-a-skill.md). Trigger tests in `tests/triggering/`.
- `scripts/check.py` covers `ask_if` validity and template placeholders.

## Delivery

Two PRs, in this order:

1. **Questionnaire to approved profile**: `ask_if` for every question, `questionnaire.py`, the skill's steps 1-8, evals for the questionnaire part.
2. **Generation**: `templates/`, `generate.py`, steps 9-11, evals for generation. The roadmap's stack-pack and estimate items follow separately.

## Left to the builder

- Exact template wording, within the rules above and the CLAUDE.md checklist in `shanraisshan/claude-code-best-practice` (read as a checklist, not copied).
- How the skill splits into `references/` files.
- Option order on screens beyond "recommended first" (the architect's rules apply).
- The slug rule details (kebab-case, ASCII).

## Calls made without the project owner

Recorded so they can be checked:

- Repos are local only; creating them on GitHub is an optional, confirmed last step.
- GitHub Actions and Lefthook are the only CI and pre-commit tools rendered in v1; others get a note.
- No LICENSE file in generated client repos.
- The approval question doubles as the tech lead's sign-off, and approval turns the ADRs from `Proposed` to `Accepted`.
- PyYAML is required for bootstrap.
- The workspace profile is the source of truth; repo copies are marked as copies.
- Hook scripts are copied into each repo; `make setup` finds the installer through `claude plugin list --json`.
- Agents and project skills are short in v1 and get richer one tested change at a time.
- House defaults (B11) are written by Claude from `house-defaults.yaml`, never by the script, so `architect` and `bootstrap` write them the same way.
