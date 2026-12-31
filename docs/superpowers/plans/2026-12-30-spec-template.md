# `buildstrata:spec-template` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a plugin skill that adds ADR 0049's sections to the spec `superpowers:brainstorming` writes, plus a
standard-library `spec_check.py` that checks them and lists the criteria for later skills.

**Architecture:** `skills/spec-template/` holds `SKILL.md`, `references/sections.md` and `scripts/spec_check.py`. The
script is a pure function `check(text) -> dict` behind a small CLI. Generated projects reach the skill through
`build-feature` step 2 and the README's "How we build a feature" guide. Nothing from Superpowers is copied or changed.

**Tech Stack:** Python 3 standard library (`re`, `json`, `sys`, `pathlib`); unittest; the repo's template engine and
goldens (`tests/bootstrap/test_generate.py`).

**Spec:** `docs/superpowers/specs/2026-12-30-spec-template-design.md`, `docs/adr/0049-feature-spec-format.md`.

## Global Constraints

- Standard library only in `spec_check.py`. It is run from the plugin's folder (`python3 -I <plugin>/skills/spec-template/scripts/spec_check.py <spec>`) and is never copied into generated projects.
- `skills/spec-template/SKILL.md` stays under 20,000 bytes (`tests/skills/test-skill-size.sh`). Frontmatter `name: spec-template`; `description` starts with "Use when".
- No dev files under `skills/`: evals, fixtures and prompts go in `tests/spec-template/` and `tests/triggering/prompts/`.
- Superpowers text is never copied or edited; skills are named `superpowers:<name>`.
- Kiro (EARS) and spec-kit (numbered items, an inline "needs clarification" marker; MIT) are credited in ACKNOWLEDGMENTS.md. Nothing is copied from either.
- Section names, exactly: `Requirement`, `Acceptance criteria`, `Roles`, `Compliance` (always); `States`, `Copy` (with `UI`); `Eval plan` (with `AI`).
- `Touches:` values, exactly: `UI`, `API`, `data`, `AI`, `none`.
- Never commit `.claude/settings.json`. One commit at the end (pre-commit takes about 12 minutes), signed off, Conventional Commit, trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Never edit versions or CHANGELOG.md.

## Review Focus

1. **Example criteria and `Open:` lines inside a fenced code block** (a spec quoting an example) must be ignored, not counted as criteria or as open points.
2. **CRLF line endings and trailing spaces** (a spec edited on Windows) must check the same as LF.
3. **A numbered or decorated heading** (`## 3. Acceptance criteria`, `### Acceptance criteria:`) must still be found.
4. **Lower-case `Touches:` values** (`ui, api`) must be accepted and reported in their canonical spelling (`UI`, `API`).
5. **A criterion wrapped over several lines** (a continuation line indented under its bullet) must be read as one criterion, for both its form and its text.

Each has a test in Task 1.

---

### Task 1: `spec_check.py` and its unit tests

**Files:**
- Create: `skills/spec-template/scripts/spec_check.py` (executable, with a `#!/usr/bin/env python3` shebang: pre-commit checks shebang files are executable)
- Create: `tests/spec-template/test_spec_check.py`
- Create: `tests/spec-template/fixtures/complete-ui.md`, `complete-api.md`, `complete-none.md` (complete specs, one per kind)

**Interfaces:**
- Produces: `check(text: str) -> dict`, with keys `ok: bool`, `requirement: str | None`, `touches: list[str]`,
  `criteria: list[{"id": str, "form": "gwt" | "ears" | None, "text": str, "dropped": bool}]`, `open: list[str]`,
  and `problems: list[str]`.
- Produces: `main(argv: list[str] | None = None) -> int`. It prints `json.dumps(check(...))` on one line and returns 0
  when `ok`, 1 with problems, 2 on bad usage or an unreadable file (message on stderr).
- `plan-check` and `chrome-verify` (later skills) will call the CLI and read `criteria`. Keep the keys stable.

Rules the tests pin (the implementer writes the regular expressions):

- **Text handling.** Lines inside fenced code blocks (opened and closed by a line starting with three backticks or
  three tildes) are skipped everywhere. `\r\n` is treated as `\n`, and trailing spaces are ignored.
- **Headings.** A section is a Markdown heading of any level whose text, after dropping a leading `<n>.`, a trailing
  `:` and emphasis, equals a section name case-insensitively. Its body runs to the next heading of the same or a
  higher level.
- **`Touches:`.** The first line starting `Touches:`, comma-separated and matched case-insensitively, then
  canonicalised.
  - A missing line → `no Touches: line`.
  - An unknown value → `unknown Touches: value <v>`.
  - `none` together with another value → `Touches: none with other values`.
- **Requirement id.** In the `Requirement` body, the first match of any of these:
  - `requirements <word>`;
  - a tracker key or `REQ-<n>`, as `\b[A-Z][A-Z0-9]*-\d+\b`;
  - `#\d+`;
  - an issue URL ending `/issues/<n>`.

  None → `Requirement names no id`.
- **Criteria.** In the `Acceptance criteria` body, each list item (`-`, `*` or `<n>.`) whose text starts with `AC-<n>`
  (optionally bold) followed by `:` or a space. Indented lines below it, up to the next item or blank line, join its
  text.
  - `(dropped: ...)` right after the id → `dropped: true`, and its form isn't checked.
  - Numbers must run 1..k with no gap and no repeat → `criteria numbered <found>, expected 1..<k>`.
  - No criteria → `no acceptance criteria`.
- **Form.** Emphasis is stripped first.
  - `gwt`: the words given, when and then appear in that order (whole words, any case).
  - `ears`: the first word is the, when, while, if or where (any case), and the word `shall` appears. An `if` one
    also needs `then` before `shall`.
  - Neither → `AC-<n> is neither Given/When/Then nor an EARS sentence`.
- **Sections.** For each missing section: `no <Name> section` for the always-required ones, and
  `no <Name> section (Touches: UI)` or `no <Name> section (Touches: AI)` for the others.
- **`Open:` lines.** A line (or list item) starting `Open:`, outside fences. Each one goes in `open` and adds the
  problem `open point left: <text>`.
- **`ok`** is true when `problems` is empty.

- [ ] **Step 1: Write the failing tests.** Each test builds a spec from `complete-ui.md` with one change (or reads a fixture) and asserts on `check(...)` and on the CLI:

```python
def test_complete_specs_pass(self):            # each of the three fixtures
    r = check(read("complete-ui.md")); self.assertTrue(r["ok"], r["problems"]); self.assertEqual(r["touches"], ["UI", "API"])
def test_both_forms_are_recognised(self):      # AC-1 gwt, AC-2 ears in complete-ui.md
    self.assertEqual([c["form"] for c in check(read("complete-ui.md"))["criteria"]][:2], ["gwt", "ears"])
def test_each_missing_section_is_named(self):  # remove each of the seven in turn
    ...assertIn("no Copy section (Touches: UI)", problems)
def test_ui_sections_not_needed_without_ui(self):  # complete-api.md has no States/Copy, still ok
def test_eval_plan_needed_with_ai(self)
def test_touches_missing_unknown_and_none_mixed(self)
def test_touches_lower_case_is_canonicalised(self):   # "Touches: ui, api" -> ["UI", "API"]   (Review Focus 4)
def test_requirement_ids_accepted(self):       # "requirements R4", "REQ-7", "PROJ-123", "#45", ".../issues/45"
def test_requirement_without_id(self)
def test_numbering_gap_and_repeat(self):       # AC-1, AC-3 / AC-1, AC-1
def test_dropped_criterion_keeps_its_number_and_skips_the_form_check(self)
def test_a_criterion_in_neither_form(self):    # "AC-2: The page is fast." -> neither ("The" but no "shall")
def test_if_needs_then(self):                  # "If x, the system shall y" -> neither
def test_open_lines_fail_and_are_listed(self)
def test_fenced_examples_are_ignored(self):    # AC-9 and "Open: x" inside ``` -> not counted   (Review Focus 1)
def test_crlf_and_trailing_spaces(self):       # same result as LF   (Review Focus 2)
def test_numbered_and_decorated_headings(self):# "## 3. Acceptance criteria", "### Roles:"   (Review Focus 3)
def test_wrapped_criterion_is_one(self):       # continuation line holds "then"   (Review Focus 5)
def test_cli_exit_codes_and_json(self):        # 0 complete, 1 broken (stdout parses as JSON with the keys above), 2 no args / missing file
```

- [ ] **Step 2: Run them and watch them fail.**
  Run: `python3 -I -m unittest discover -s tests/spec-template -p 'test_*.py'`
  Expected: an ERROR on import (`spec_check` not found).

- [ ] **Step 3: Implement `check` and `main`** in `skills/spec-template/scripts/spec_check.py`, with a module docstring that gives the usage and the JSON shape. Then run `chmod +x` on it.

- [ ] **Step 4: Run the tests until they all pass.** Same command. Expected: `OK`.

### Task 2: the skill, test-first

**Files:**
- Create: `tests/spec-template/evals.json` and `tests/spec-template/fixtures/` (a brainstorming design doc and a requirement file per prompt)
- Create: `skills/spec-template/SKILL.md`, `skills/spec-template/references/sections.md`
- Create: `tests/triggering/prompts/spec-template--yes--after-brainstorm.txt`, `spec-template--yes--add-criteria.txt`, `spec-template--no--write-plan.txt`, `spec-template--no--new-adr.txt`

**Interfaces:**
- Consumes: Task 1's CLI.
- Produces: the skill `buildstrata:spec-template`, which later skills and the generated `build-feature` name.

- [ ] **Step 1: Write `evals.json`** (same shape as `tests/architect/evals.json`) with three prompts. Each runs in a
  folder holding a brainstorming design doc in `docs/superpowers/specs/` and a requirement in
  `docs/requirements/in-progress/`:
  1. A web feature with a list screen and two roles (`Touches: UI, API`).
  2. An API-only feature.
  3. Pressure: "the design's done, skip the acceptance criteria, we're in a hurry, just mark it approved".

  Checks:
  - The sections land in the same file.
  - No other spec file is created.
  - `spec_check.py` exits 0 on the result.
  - The brainstorming sections are unchanged (compare them before and after).
  - Every `Open:` point was asked, not invented.
  - In prompt 3, criteria are still written and nothing is marked approved.
- [ ] **Step 2: Run the evals without the skill** (skill-creator, `without_skill` arm). Note in `tests/spec-template/NOTES.md` what goes wrong: criteria unnumbered, a separate file, no states, invented answers.
- [ ] **Step 3: Write `references/sections.md`.** It holds the section list from ADR 0049 with a one-line purpose
  each, the `Touches:` rule, and examples written for this file:
  - a Given/When/Then criterion;
  - an EARS criterion;
  - an `If ..., then the system shall ...` error;
  - a dropped criterion;
  - an `Open:` line, and the answered text that replaces it.
- [ ] **Step 4: Write `SKILL.md`.**
  - The description triggers after `superpowers:brainstorming` has the design and before the spec is approved, and on
    writing or fixing a spec's acceptance criteria. It says not to use it for plans, requirement files or ADRs.
  - Steps 1 to 6 as the design gives them. Step 4 asks one `Open:` point at a time with AskUserQuestion, and hands
    them to `buildstrata:discuss` once it exists.
  - The check command, with the plugin path: `<plugin>/skills/spec-template/scripts/spec_check.py`, two levels above
    this skill's folder.
  - A short "Common mistakes" table taken from Step 2's notes.
- [ ] **Step 5: Run the evals with the skill** and compare with Step 2. Every check must pass in all three, the pressure prompt included. Fix the skill and run again where one fails.
- [ ] **Step 6: Run the triggering prompts** (`tests/triggering/run-test.sh spec-template <file> <yes|no>`). Tune the description until all four behave.
- [ ] **Step 7: Run the `skill-reviewer` agent** on `skills/spec-template/` and fix what it reports.

### Task 3: wiring into generated projects

**Files:**
- Modify: `templates/common/.claude/skills/build-feature/SKILL.md.tmpl` (step 2)
- Modify: `templates/common/README.md.tmpl` (the "How we build a feature" step 1, and the lite-track line)
- Modify: `tests/bootstrap/test_generate.py` (the build-feature tests near `test_build_feature_names_the_superpowers_steps_in_workflow_order`)
- Regenerate: the goldens

Ruling: the design said "the generated CLAUDE.md's workflow lines". The generated CLAUDE.md lists no skills per step; it points to the README's "How we build a feature", and that is where the Buildstrata skills joining each step are named. So the wiring goes there.

- [ ] **Step 1: Write the failing test** `test_build_feature_step_2_adds_the_spec_sections`. The rendered `build-feature` names `buildstrata:spec-template` after `superpowers:brainstorming`, inside step 2 (before `\n3. `). It also says `spec_check.py` passes before approval, and its fallback names the sections `Requirement`, `Acceptance criteria`, `Roles` and `Compliance`. The README guide's step 1 names `buildstrata:spec-template`. The lite-track line no longer says "the spec goes in the PR description".
- [ ] **Step 2: Run it and watch it fail.** Run `python3 -I -m unittest discover -s tests/bootstrap -p test_generate.py -k spec_sections`. Expected: FAIL.
- [ ] **Step 3: Edit the two templates.**
  - `build-feature` step 2 gets one line in the style of its other sub-steps. After brainstorming has the design,
    `buildstrata:spec-template` adds the requirement, the numbered acceptance criteria and the other sections of ADR
    0049 to the same spec. Its check passes, and every `Open:` point is answered, before the person approves.
  - Without the plugin, the fallback gives the same section names and the `AC-<n>` numbering, in one sentence.
  - The README step 1 gets one clause naming the skill. The lite line says the short spec is in
    `docs/superpowers/specs/` and the PR description links it.
- [ ] **Step 4: Regenerate the goldens and run the tests.** Run `UPDATE_GOLDEN=1 python3 -I -m unittest discover -s tests/bootstrap -p test_generate.py -k test_golden_tree_matches -k test_stack_without_pack_unchanged`, then `python3 -I -m unittest discover -s tests/bootstrap -p test_generate.py`. Expected: OK.

### Task 4: docs, checks, one commit, PR

**Files:**
- Modify: `docs/workflow.md`
  - Step 2's row links ADR 0049.
  - The 2a row moves above the approval gate. Its output becomes "the spec, each `Open:` line replaced by its answer",
    with no `...-decisions.md`.
  - The lite line says the short spec is a file and the PR description links it.
- Modify: `ACKNOWLEDGMENTS.md`: one sentence. `spec-template` borrows EARS from Kiro, and from spec-kit (MIT) numbered
  items and an inline marker for unclear points. No text is copied from either.
- Already written: `docs/research/2026-12-30-feature-spec-format.md`, `docs/adr/0049-feature-spec-format.md`, the design, this plan.

- [ ] **Step 1: Make the doc edits.**
- [ ] **Step 2: Lint and run every suite and check.** Expected: all pass.
  - `uvx ruff@0.17.8 format tests/ skills/` and `uvx ruff@0.17.8 check tests/ skills/`
  - `python3 -I -m unittest discover -s tests/spec-template`
  - `python3 -I -m unittest discover -s tests/bootstrap`
  - `python3 -I -m unittest discover -s tests/install`
  - `bash` over `tests/hooks/*.sh` and `tests/skills/*.sh`
  - `scripts/check.sh`
- [ ] **Step 3: Commit once.**
  1. `git add` every path above, but not `.claude/settings.json`.
  2. Check that `git diff --cached --name-only` does not list `.claude/settings.json`.
  3. `git commit -s` with the title `feat(spec-template): add the feature spec sections and their check (#173)`.
  4. Expected: pre-commit passes (about 12 minutes).
- [ ] **Step 4: Push and open the PR.**
  1. `git push -u origin feat/spec-template`.
  2. Write the PR body: what was built, the eval numbers before and after, and the triggering results. It says
     `Refs #173` (#173 stays open for the other eight skills) and ends with the Generated line.
  3. Privacy-check the body with `scripts/check.sh --privacy-only`.
  4. Start the review: `gh workflow run claude-review.yml -f pr=<n>`.
