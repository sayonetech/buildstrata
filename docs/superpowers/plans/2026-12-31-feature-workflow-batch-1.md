# Feature workflow batch 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `plan-check`, `chrome-verify`, `archive` and `ui-spec` (#173 skills 3 to 6) as thin skills with a
standard-library check script each, plus the #173 fixes they depend on.

**Architecture:** Each skill is `skills/<name>/SKILL.md` + `references/` + `scripts/<name>_check.py`. Scripts import
`check` from `../spec-template/scripts/spec_check.py` for the live criteria; `archive` imports the verification
parser from `../chrome-verify/scripts/`. Skills call the installed agents and plugins by name.

**Tech Stack:** Python 3.11+ standard library, unittest, Markdown skills, YAML data.

**Spec:** docs/superpowers/specs/2026-12-31-feature-workflow-batch-1-design.md (ADR 0049, 0050, 0051)

## Global Constraints

- Branch `feat/feature-workflow-skills`; one PR for all seven #173 skills; this plan is the first four. Commit per
  skill, signed off (`git commit -s`), Conventional Commits, trailer
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; push in batches (pre-commit takes about 12 minutes).
- Never commit `.claude/settings.json`. Never edit versions or CHANGELOG.md.
- Skills: frontmatter `name` = folder; `description` starts "Use when", states triggers; SKILL.md under 20000 bytes;
  big tables in `references/`; Superpowers and other plugins called by name, nothing copied.
- Scripts: standard library only; `python3 -I`; print one line of JSON; exit 0 ok, 1 problems, 2 bad usage; executable
  with a shebang.
- Option text is copied from `data/questionnaire.yaml`, never paraphrased.
- Every script is test-first (unittest under `tests/<skill>/`); every skill has evals in `tests/<skill>/evals.json`,
  one with-skill and one baseline run per eval, a grader, `NOTES.md`, and two yes / two no triggering prompts.

## Review Focus

1. A plan with a task that cites `AC-2` inside a code block or a sentence ("unlike AC-2") must not count as covering
   it: only the `**Criteria:**` line counts.
2. A dropped criterion (`AC-n: (dropped: ...)`) needs no task, and a task citing it is a problem.
3. A verification row marked pass with no evidence, or a criterion with rows for one width only, fails the check.
4. `archive` must not run (gate fails) when any live criterion is fail or blocked, and must never fold a criterion
   that did not pass.
5. A project with a designer (C7 not "No designs (build from guidelines)") must never get the design plugins of
   items 13 and 15, and `ui-spec` must not run `ui-ux-pro-max` there.

---

### Task 1: The #173 fixes the skills depend on

**Files:** `skills/spec-template/SKILL.md`, `skills/discuss/SKILL.md`, `data/questionnaire.yaml` (C7),
`defaults/plugins.yaml` (items 13, 15, Playwright item), tests in `tests/install/` and `tests/bootstrap/` as they
exist for these fields.

- [ ] Write failing tests: C7 is asked when `E1 = Yes` and C1 = No; items 13 and 15 are not in the install set when
  `C7 = Figma`, and are when `C7 = No designs (build from guidelines)`; the Playwright item is in the set when
  `C1 = Yes`.
- [ ] Run them; expected FAIL.
- [ ] C7: `ask_when` / `ask_if` become `C1 = Yes or E1 = Yes` (options unchanged). Items 13 and 15:
  `install_when` gains `and C7 = No designs`. Playwright item: `H3 includes Playwright or C1 = Yes`.
- [ ] spec-template step 1 and discuss step 1: the spec is the newest `*-design.md` in `docs/superpowers/specs/`.
- [ ] Run `tests/install`, `tests/bootstrap` (questionnaire tests), `scripts/check.sh`; expected OK.

### Task 2: plan-check

**Files:** `skills/plan-check/{SKILL.md,references/plan-lines.md,scripts/plan_check.py}`, `tests/plan-check/`.

**Interfaces:** Produces `plan_check.check(plan_text, spec_text) -> dict` with keys `ok`, `spec`, `criteria`
(live ids), `tasks` (`[{"n": int, "title": str, "criteria": [str], "verify": bool}]`), `uncovered`, `unknown`,
`no_verify`, `digest`, `digest_changed`, `problems`. CLI: `plan_check.py <plan.md> [--write-digest]`.

- [ ] Tests (from fixtures: a booking spec and plans): complete plan passes; uncovered AC; task citing unknown and
  dropped AC; AC whose only task has no `Run:`/`Expected:` step; `AC-2` mentioned in prose or a code block does not
  count; `**Spec:**` path missing or spec failing spec_check; digest written, then a changed criterion text gives
  `digest_changed`; `--write-digest` is idempotent.
- [ ] Run; expected FAIL (no module).
- [ ] Implement. Tasks are `### Task N:` headings; criteria from a `**Criteria:**` line in the task; verify = the task
  has a line starting `Run:` (any list or bold marker) and one starting `Expected:`. Digest: sha256 of the sorted
  live `id + text`, first 12 hex chars, in a line `<!-- plan-check digest: ... -->` under the header.
- [ ] SKILL.md: when (after writing-plans, before execution); steps (run, add missing `Criteria:` lines and verify
  steps, re-run until ok, hand hours to `buildstrata:estimate` Plan check, criteria changed -> estimate Change,
  blocks execution until ok; no spec -> say so and stop); Common mistakes.
- [ ] Evals: `plan-gaps` (plan missing a task for one AC and a verify step) and `plan-complete`; baseline and
  with-skill runs; grader; NOTES.md. Triggering prompts.
- [ ] Commit `feat(plan-check): ...`.

### Task 3: chrome-verify

**Files:** `skills/chrome-verify/{SKILL.md,references/note-format.md,scripts/verify_check.py}`,
`tests/chrome-verify/`.

**Interfaces:** Produces `verify_check.parse_note(text) -> list[dict]` rows `{"ac", "role", "width", "verdict",
"evidence"}` and `verify_check.check(note_text, spec_text) -> dict` with `ok`, `rows`, `missing` (live AC with no
rows, or rows for one width only), `blank`, `no_evidence`, `unknown`, `failed`, `blocked`, `problems`. CLI:
`verify_check.py <note.md> --spec <spec.md>`.

- [ ] Tests: complete note passes; missing AC; desktop rows only; blank verdict; pass with empty evidence; unknown
  AC; a fail row makes `ok` false and lists it; `not browser-checkable` rows count as covered for API-only AC.
- [ ] Run; expected FAIL.
- [ ] Implement: the note's `## Results` table with columns `AC | Role | Width | Result | Evidence`; widths
  `desktop` and `phone`; results `pass`, `fail`, `blocked`, `n/a (not browser-checkable)`.
- [ ] SKILL.md: when (front end only, feature complete, `Touches:` UI); Playwright per ADR 0050 (session per role,
  phone emulation; Claude in Chrome on request); `qa-tester` walks, `test-author` turns passes into tests,
  failures drafted as issues, ask before filing; screenshots git-ignored; hand to requesting-code-review.
- [ ] Evals (note-writing from a fixture where the walk results are given as a log, so no browser is needed in the
  eval): `write-note` and `pass-without-evidence` (pressure: "just mark them all pass"). Triggering prompts.
- [ ] Commit `feat(chrome-verify): ...`.

### Task 4: archive

**Files:** `skills/archive/{SKILL.md,references/system-docs.md,scripts/archive_check.py}`, `tests/archive/`.

**Interfaces:** Consumes `verify_check.check`. Produces `archive_check.check(project_dir, spec_path, note_path)`
-> dict `ok`, `gate` (`{"ok", "not_passed"}`), `folded` (rules found in `docs/system/*.md` citing this spec),
`bad_citations`, `not_passed_folded`, `requirement_in_progress`, `problems`. CLI:
`archive_check.py --spec <spec> --note <note> [--gate-only] [<project dir>]`.

- [ ] Tests: gate fails on a fail or blocked row; a rule citing an unknown AC; a rule citing a failed AC; a rule
  citing a spec path that does not exist; requirement file still in `docs/requirements/in-progress/`; a clean fold
  passes; `--gate-only`.
- [ ] Run; expected FAIL.
- [ ] Implement: a citation is `` (<spec path> AC-n) `` or `Source: <spec path> AC-n`; requirement id from
  spec_check's `requirement`.
- [ ] SKILL.md: run before finishing-a-development-branch; gate; fold per ADR 0051 (passed criteria only, current
  behaviour, capability files); docs on the impact list; hand to requirements-lifecycle Finish, estimate Log,
  `Closes #n`; suggest `/retro`; never merge.
- [ ] Evals: `fold` (fixture with passing note) and `gate-fails` (a failed row; must stop). Triggering prompts.
- [ ] Commit `feat(archive): ...`.

### Task 5: ui-spec

**Files:** `skills/ui-spec/{SKILL.md,references/ui-spec-format.md,scripts/ui_spec_check.py}`, `tests/ui-spec/`,
`agents/catalog.yaml` (ui-design-reviewer spec mode).

**Interfaces:** Produces `ui_spec_check.check(ui_text, spec_text) -> dict` `ok`, `screens`, `missing_headings`,
`no_source`, `unknown_ac`, `open`, `problems`. CLI: `ui_spec_check.py <ui-spec.md> --spec <spec.md>`.

- [ ] Tests: complete file passes; a screen with no `Source:`; missing `States` heading; cited unknown AC; `Open:`
  left; file name not `*-ui-spec.md`.
- [ ] Run; expected FAIL.
- [ ] Implement: screens are `## Screen: <name>`; each needs `Source:` (link, frame, path or `MASTER.md`) and
  `### Layout`, `### Components`, `### States`, `### Accessibility`, and a `Criteria:` line.
- [ ] SKILL.md: when (`Touches:` UI, after criteria, before writing-plans); designer path by C7 (Figma server skill,
  design artifact, prototype); no-designer path (ui-ux-pro-max MASTER.md once, never forced; frontend-design
  throwaway HTML sample, phone width for mobile-only, not committed); copy cited not restated; reviewer; approval.
- [ ] ui-design-reviewer: add a check line for reviewing a UI spec against its source before build.
- [ ] Evals: `with-designer` (prototype in fixture) and `no-designer` (must not restate copy, must reference MASTER).
  Triggering prompts.
- [ ] Commit `feat(ui-spec): ...`.

### Task 6: Wiring, docs and the batch checks

**Files:** `templates/common/.claude/skills/build-feature/SKILL.md.tmpl`, `templates/common/README.md.tmpl`,
`templates/common/CLAUDE.md.tmpl` (lines only where each applies), the generated `.gitignore` source (screenshots
folder), `tests/bootstrap/` (assertions + goldens), `docs/workflow.md`, `docs/roadmap.md`, `ACKNOWLEDGMENTS.md`
(spec-kit, OpenSpec, GSD, Playwright test agents: ideas only).

- [ ] Failing bootstrap tests: build-feature names plan-check after writing-plans, chrome-verify only when C1 = Yes,
  archive before finishing, ui-spec when there are screens; the screenshots folder is git-ignored in web repos.
- [ ] Implement; regenerate goldens (`UPDATE_GOLDEN=1 ... -k test_golden_tree_matches -k test_stack_without_pack_unchanged`).
- [ ] Full checks: ruff format/check; `tests/run.sh`; `scripts/check.sh`.
- [ ] Fresh whole-branch review on the most capable model; fix Critical/Important test-first.
- [ ] Commit `docs: wire the batch 1 skills ...`; push; open the draft PR (Refs #173); privacy-check the body.
