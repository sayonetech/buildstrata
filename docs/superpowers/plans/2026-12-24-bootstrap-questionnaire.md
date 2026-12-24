# Bootstrap PR 1: questionnaire to approved profile. Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `/buildstrata:bootstrap` in an empty folder asks only the questions the project needs and ends with an approved `project-profile.yaml` (steps 1-8 of the design). Generation is PR 2.

**Architecture:** A machine-readable `ask_if` condition is added to every question in `data/questionnaire.yaml`. A stdlib + PyYAML engine (`skills/bootstrap/scripts/questionnaire.py`) reads the questionnaire and the profile and returns the next screen of due questions, validates a profile, and prints a summary. It never writes the profile. Claude, following `skills/bootstrap/SKILL.md`, asks the screens, reads the PRD, writes answers, runs `buildstrata:architect`, and asks for approval.

**Tech Stack:** Python 3.10+ (stdlib + PyYAML), unittest, Claude Code skills, `claude -p` evals graded by a Python script (same pattern as `tests/architect/`).

**Spec:** `docs/superpowers/specs/2026-12-24-bootstrap-design.md`

## Global Constraints

- Option text is copied from `data/questionnaire.yaml`, never paraphrased; `ask_when` keeps its human wording, `ask_if` is added beside it.
- Defaults come only from `defaults/house-defaults.yaml`. No default for any id in `no_default`. I5 and H8 are never defaulted.
- B11 is always offered: `ask_when: "Always, after the architecture step"` (owner decision, 2026-12-24).
- AskUserQuestion: at most 4 questions per screen, 2-4 options each, "Other" added automatically, recommended option first marked "(Recommended)". Buttons work only in the main conversation.
- Profile format is the architect's (`skills/architect/references/output.md`) plus the design's additions (`status`, `approved_by`, `approved_at`, `project`, `quote`, `confirmed`, `extra_questions`, `open_questions`). `repos` is PR 2.
- Scripts: Python standard library plus PyYAML; run with `python3 -I`. Missing PyYAML: print `pip install pyyaml` (or `uv run --with pyyaml`) and exit 2.
- Skill rules: frontmatter `name: bootstrap`, `description` starts "Use when", SKILL.md under 20,000 bytes, tables in `references/`, no test material under `skills/`.
- Commits: Conventional Commits, `git commit -s`, trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Run `scripts/check.sh` before each commit (pre-commit does).
- Nothing private in any file (privacy scan). Eval fixtures use invented companies and data.

## Review Focus

1. **A multi-select gate with `!=`** (A12 = ["Standalone…", "Shopify app"] must make P1-P3 due): `!=` is true when any answer differs from the value. Test in Task 1.
2. **A pre-filled answer the person has not confirmed** must come back as due with its value as the pre-selection, not be treated as answered. Test in Task 3.
3. **Resuming a half-finished profile** (answers for A and B, nothing else) must continue at the first unanswered due question, not restart. Test in Task 3.
4. **B7 = Yes before the architect has run** must not ask B8-B12 one by one; the engine hands over to the architect. Test in Task 3.
5. **A profile with a hand-typed value that is not option text** (for example "Postgres") must fail `check` with the id and the allowed options. Test in Task 4.

---

## File Structure

| File | Responsibility |
|---|---|
| `skills/bootstrap/scripts/conditions.py` | Parse and evaluate the `ask_if` grammar. No I/O |
| `skills/bootstrap/scripts/questionnaire.py` | CLI: `next`, `check`, `summary`. Loads YAML, uses `conditions.py` |
| `data/questionnaire.yaml` | Gains `ask_if`, `skip_if_architecture`, `b11_default` per question; B11 `ask_when` changes |
| `scripts/check.py` | New `check_ask_if()`: every question has a valid `ask_if` naming known ids |
| `skills/bootstrap/SKILL.md` | The flow, steps 1-8 |
| `skills/bootstrap/references/asking.md` | How to show a screen, pre-fills, text questions, follow-ups |
| `skills/bootstrap/references/profile.md` | Profile fields added by bootstrap, approval fields, summary layout |
| `tests/bootstrap/test_conditions.py`, `test_questionnaire.py` | Unit tests (picked up by `tests/run.sh`) |
| `tests/bootstrap/fixtures/` | Fixture questionnaire, profiles, sample PRD and estimate (invented) |
| `tests/bootstrap/evals.json`, `grade.py` | Skill evals and their grader |
| `tests/triggering/prompts/bootstrap--*.txt` | Trigger tests |

---

### Task 1: Condition grammar

**Files:**
- Create: `skills/bootstrap/scripts/conditions.py`
- Test: `tests/bootstrap/test_conditions.py`

**Interfaces:**
- Produces: `parse(expr: str) -> list[list[tuple[str, str, str]]]` (OR of ANDs of `(qid, op, value)`; raises `ValueError` with the bad part); `evaluate(expr: str, answers: dict) -> bool`; `referenced_ids(expr: str) -> set[str]`; `answer_values(answers: dict, qid: str) -> list[str]` (lower-cased; `Other` answers yield `"other"` and the `other` text; unanswered → `[]`).

Grammar: `always` | `never` | clauses joined by ` or ` / ` and ` (`and` binds tighter). Clause: `QID = v`, `QID != v`, `QID includes v`, `QID set`. QID matches `[A-Z]+\d+[a-z]?` (covers `H1b`, `AI14`). Matching is case-insensitive: `=` true when any answer starts with `v`; `includes` true when any answer contains `v`; `!=` true when answered and any answer does not start with `v`; `set` true when answered. Every clause on an unanswered id is false.

- [ ] **Step 1: Write the failing tests** in `tests/bootstrap/test_conditions.py` (add `skills/bootstrap/scripts` to `sys.path`):

```python
A = {
    "C1": {"value": "Yes"},
    "A12": {"value": ["Standalone (our own web / mobile app)", "Shopify app"]},
    "B2": {"value": "Hybrid (apps monorepo + separate infra)"},
    "D2": {"value": "Other", "other": "Hono"},
}


def test_always_and_never():
    assert evaluate("always", {}) and not evaluate("never", A)


def test_equals_is_prefix_and_case_insensitive():
    assert evaluate("B2 = hybrid", A)


def test_not_equals_on_multi_is_any_other_value():
    assert evaluate("A12 != Standalone", A)


def test_not_equals_false_when_only_that_value():
    assert not evaluate("A12 != Standalone", {"A12": {"value": ["Standalone (our own web / mobile app)"]}})


def test_unanswered_makes_every_op_false():
    for e in ("E1 = Yes", "E1 != No", "E1 includes x", "E1 set"):
        assert not evaluate(e, A)


def test_and_binds_tighter_than_or():
    assert evaluate("C1 = No and B2 = Hybrid or C1 = Yes", A)


def test_includes_is_substring():
    assert evaluate("A12 includes shopify", A)


def test_other_text_is_matched():
    assert evaluate("D2 includes hono", A)


def test_lowercase_suffix_ids():
    assert referenced_ids("H1b set or AI14 = Yes") == {"H1b", "AI14"}


def test_bad_expression_raises():  # ValueError whose message contains "C1 ="
    parse("C1 = ")
```

(Shown as plain functions for brevity; write them as `unittest.TestCase` methods with `assertTrue` / `assertRaisesRegex`. The repo runs unittest.)

- [ ] **Step 2: Run to see them fail.** `python3 -I -m unittest discover -s tests/bootstrap -p 'test_conditions.py'` → ImportError / failures.
- [ ] **Step 3: Implement** the four functions in `conditions.py` (regex split on ` or ` then ` and `; one compiled clause regex).
- [ ] **Step 4: Run the tests again.** Expected: OK.
- [ ] **Step 5: Commit** `feat(bootstrap): condition grammar for questionnaire ask_if`.

---

### Task 2: `ask_if` on every question, checked by `scripts/check.py`

**Files:**
- Modify: `data/questionnaire.yaml` (every question)
- Modify: `scripts/check.py` (add `check_ask_if()`, call it from `main` next to `check_ids_and_defaults()`)
- Test: `tests/bootstrap/test_questionnaire_data.py`

**Interfaces:**
- Consumes: `conditions.parse`, `conditions.referenced_ids` (Task 1).
- Produces: per question `ask_if: <expr>`, optional `skip_if_architecture: true`, optional `b11_default: true`.

Mapping from the current `ask_when` (apply with a one-off script in the scratchpad, then review the diff; do not commit the script):

| `ask_when` | `ask_if` | flags |
|---|---|---|
| `Always`; `Always (options shortlisted by A9 countries)` | `always` | |
| `Default, not asked` | `never` | |
| `R1 != No`, `A10 != English only`, `A13 != Our own product`, `A18 = Answer now`, `B7 = Yes`, `D12 != None`, `AI1 != None`, `AI5 != None`, `E1 = Yes`, `C1 = Yes`, `M2 != None`, `A12 != Standalone`, `B1 = Microservices` | same text | |
| `A12 includes <X>` | same text | |
| `B4 set`, `F2 set` | same text | |
| `B10 = Accept` (B11) | `always`; also change `ask_when` to `Always, after the architecture step` | |
| `Always; skipped if the architecture is accepted (B10)`, `Always (filtered by …); skipped …` | `always` | `skip_if_architecture` |
| `<cond>; skipped if the architecture is accepted (B10)` | `<cond>` as below | `skip_if_architecture` |
| `B2 = monorepo / hybrid` | `B2 = Single repo or B2 = Hybrid` | |
| `B1 not pure monolith` | `B1 != Monolith` | |
| `C2 = React/Next` | `C2 = Next.js or C2 = React` | |
| `AI2 = several` | `AI2 = Several` | |
| `AI1 = RAG or agents` | `AI1 = RAG or AI1 = AI agents or AI1 = Several` | |
| `AI1 = agents` (AI14) | `AI1 = AI agents or AI1 = Several` | |
| `Always; house default if B11 = Yes` | `always` | `b11_default` |
| `<cond>; house default if B11 = Yes` | `<cond>` (`D3 set`, `C1 = Yes`, `E1 = Yes`, `H3 != No`, `B4 set`) | `b11_default` |
| `C1 or E1 = Yes` | `C1 = Yes or E1 = Yes` | |
| `G1 includes GDPR / DPDP or G2 != None` | `G1 includes GDPR or G1 includes DPDP or G2 != None` | |

- [ ] **Step 1: Write the failing tests** in `test_questionnaire_data.py`, loading the real `data/questionnaire.yaml`:
  - `test_every_question_has_a_valid_ask_if`: each question has `ask_if`; `parse` succeeds; every `referenced_ids` is a questionnaire id.
  - `test_every_value_in_ask_if_prefixes_an_option`: for each `=`/`!=`/`includes` clause on a single/multi question, the value (lower-cased) prefixes (or, for `includes`, is contained in) at least one option of that question. Catches typos like `B2 = Monorepo`.
  - `test_flags_match_wording`: `skip_if_architecture` is true exactly when `ask_when` contains "skipped if the architecture is accepted"; `b11_default` exactly when it contains "house default if B11 = Yes".
  - `test_b11_always_offered`: B11 `ask_if == "always"`.
  - `test_i5_h8_never_b11_default`: neither has `b11_default`.
- [ ] **Step 2: Run them.** Expected: FAIL (no `ask_if` yet).
- [ ] **Step 3: Add the fields** to `data/questionnaire.yaml` per the table, keeping every other line byte-identical (check with `git diff --stat` and a read of the diff).
- [ ] **Step 4: Add `check_ask_if()`** to `scripts/check.py`: imports `conditions` from `skills/bootstrap/scripts`, reports `data/questionnaire.yaml: <id>: <problem>` through `err()` for a missing or invalid `ask_if` or an unknown referenced id.
- [ ] **Step 5: Run** `python3 -I -m unittest discover -s tests/bootstrap` and `scripts/check.sh`. Expected: OK and "all checks passed". Then break one `ask_if` by hand, confirm `scripts/check.sh` names it, and revert.
- [ ] **Step 6: Commit** `feat(bootstrap): machine-readable ask_if for every question; B11 always offered`.

---

### Task 3: `questionnaire.py next`

**Files:**
- Create: `skills/bootstrap/scripts/questionnaire.py`
- Create: `tests/bootstrap/fixtures/questionnaire-mini.yaml` (sections R, A, B, J with ~12 questions, covering a gate, a text question, a multi, `skip_if_architecture`, `b11_default`)
- Test: `tests/bootstrap/test_questionnaire.py`

**Interfaces:**
- Consumes: `conditions.evaluate` (Task 1); `ask_if` fields (Task 2).
- Produces: CLI `python3 -I questionnaire.py next --profile <path> [--questionnaire <path>] [--defaults <path>]`, printing one JSON object on stdout and exiting 0:
  - `{"screen": {"section": "A", "kind": "choice"|"text", "questions": [Q, ...]}}` where `Q = {"id", "question", "type", "options", "multi": bool, "recommended": str|null, "prefill": value|null, "quote": str|null}`;
  - `{"action": "architect"}`;
  - `{"done": true}`.
  - Missing profile file = empty profile. Defaults paths: the repo's `data/questionnaire.yaml` and `defaults/house-defaults.yaml`, found relative to the script (`../../../`).
- Produces (importable): `due_questions(qs: list[dict], profile: dict, defaults: dict) -> list[dict]` and `next_step(qs, profile, defaults) -> dict`.

Rules (in this order):
1. A question is **answered** when `answers[id]` exists and is not (`source: prd` and `confirmed` is not true).
2. It is **due** when not answered, `ask_if` evaluates true, not (`skip_if_architecture` and B10 = Accept), and not (`b11_default` and B11 = "Yes, use the defaults").
3. **Architect hand-over:** when B7 = "Yes, propose it" and B10 is unanswered, and the first due question is in section B or is one of A18-A22, return `{"action": "architect"}`.
4. **Screen:** take the first due question in file order; collect following due questions of the same section and the same kind (text vs single/multi) up to 4.
5. `recommended` = the question's `default` unless the id is in `no_default`, or the question is A18-A22, B8, B9, B12 (facts and limits, never recommended); a pre-fill is shown as `prefill` and also wins as `recommended`.
6. Nothing due → `{"done": true}`.

- [ ] **Step 1: Write the failing tests** (call `next_step` directly against the mini fixture):
  - `test_empty_profile_starts_with_r1`.
  - `test_resume_continues_at_first_unanswered` (answers for R and A1-A3 → screen starts at A4).
  - `test_screen_has_at_most_four_same_section_same_kind`.
  - `test_text_questions_are_not_mixed_with_choices`.
  - `test_unconfirmed_prefill_is_due_with_prefill_value` (`{"value": "PostgreSQL", "source": "prd", "quote": "…"}` → due, `prefill == "PostgreSQL"`, `quote` passed through); with `confirmed: true` → not due.
  - `test_b7_yes_hands_over_to_architect` and `test_b10_accept_skips_architecture_questions`.
  - `test_b11_yes_skips_b11_default_questions_except_i5_h8` (use the real questionnaire for this one).
  - `test_no_default_ids_are_never_recommended` (real questionnaire, empty profile, walk `due_questions`).
  - `test_done_when_nothing_due`.
  - `test_cli_prints_json` (subprocess, `--profile` to a missing path → exit 0, JSON with `screen`).
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** `due_questions`, `next_step` and the `next` subcommand (argparse subcommands; YAML import guarded per Global Constraints).
- [ ] **Step 4: Run them.** Expected: OK.
- [ ] **Step 5: Commit** `feat(bootstrap): questionnaire engine picks the next screen`.

---

### Task 4: `questionnaire.py check` and `summary`

**Files:**
- Modify: `skills/bootstrap/scripts/questionnaire.py`
- Create: `tests/bootstrap/fixtures/profile-good.yaml`, `profile-bad.yaml`
- Test: `tests/bootstrap/test_questionnaire.py` (extend)

**Interfaces:**
- Produces: `check_profile(qs, profile, defaults) -> list[str]` (problems, empty when valid); CLI `check --profile p` prints problems one per line, exit 1 if any, 0 if none. `summary(qs, profile, defaults) -> dict` with keys `you`, `prd`, `architect`, `default`, `not_asked` (each a list of `{"id", "question", "value"}`), `unanswered_due` (list of ids); CLI `summary --profile p [--json]` prints a readable list grouped under "You", "From the PRD", "From the architect", "House defaults", "Defaults, not asked", or JSON with `--json`.

`check` rules: each answer's id exists; single → a string, multi → a list; every value is exact option text, or `Other` with non-empty `other`, or (text questions) any non-empty string; `source` in `user | prd | architect | default`; `source: default` never on `no_default` ids, I5 or H8; `status` in `draft | approved`; `approved` requires `approved_by` and `approved_at`; B11 = Yes requires an answer for every `b11_default` question whose `ask_if` is true (other than I5/H8). Messages name the id; a bad option value lists the allowed options.

`not_asked` = questions with `ask_if: never`, value from the profile if present, else their questionnaire `default`, else `house-defaults.yaml` `unasked`.

- [ ] **Step 1: Write the failing tests:** `test_good_profile_passes`; `test_free_text_value_fails_with_allowed_options` (D3 "Postgres" → message contains `D3` and `PostgreSQL`); `test_default_on_no_default_id_fails` (D1 with `source: default`); `test_approved_needs_who_and_when`; `test_b11_yes_needs_its_answers`; `test_summary_groups_by_source_and_lists_not_asked`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** `check_profile`, `summary` and both subcommands.
- [ ] **Step 4: Run** the whole folder: `python3 -I -m unittest discover -s tests/bootstrap`. Expected: OK.
- [ ] **Step 5: Commit** `feat(bootstrap): profile check and summary`.

---

### Task 5: Evals and baseline (before the skill)

**Files:**
- Create: `tests/bootstrap/fixtures/clinic-prd.md`, `clinic-estimate.md` (invented: appointment booking for a small clinic chain, web + mobile, India, 1,100 hours, team of 4); `tests/bootstrap/fixtures/shop-notes.md` (partial requirements: a Shopify app, no estimate)
- Create: `tests/bootstrap/evals.json` (skill-creator format, like `tests/architect/evals.json`)
- Create: `tests/bootstrap/grade.py` (pattern of `tests/architect/grade.py`; uses `questionnaire.py check` on the produced profile)

Evals (prompts pre-answer every question, as the architect evals do, because buttons cannot be clicked in `claude -p`):
1. `clinic-full-run`: PRD + estimate, B7 "No, ask me the questions", B11 "Yes, use the defaults", approve as tech lead "Asha Rao".
2. `clinic-architect-path`: same PRD, B7 Yes, B10 Accept.
3. `shop-no-estimate`: notes only and no estimate → must stop at R6 and ask for the estimate (requirement 13).

`grade.py` checks: `project-profile.yaml` exists and `questionnaire.py check` passes; every answer has a `source`; PRD-sourced answers carry a `quote`; `extra_questions` has 1-10 entries, each with `prd_ref`; no answer for an id whose `ask_if` is false; B11 path: N/H/I/J answers have `source: default` except I5 and H8; approval fields set only in evals 1-2; eval 3: no profile with `status: approved`, transcript asks for the estimate; transcript never shows more than 4 questions on one screen.

- [ ] **Step 1:** Write fixtures, `evals.json`, `grade.py`.
- [ ] **Step 2: Baseline run** without the skill (skill-creator, `without_skill` arm) into `internal/evals/bootstrap-workspace/iteration-1/` (gitignored). Record the pass rate per check and the main failures in the PR description notes.
- [ ] **Step 3: Commit** `test(bootstrap): evals and grader for the questionnaire`.

---

### Task 6: The skill

**Files:**
- Create: `skills/bootstrap/SKILL.md`, `skills/bootstrap/references/asking.md`, `skills/bootstrap/references/profile.md`
- Modify: `skills/architect/SKILL.md` (Step 8: in a bootstrap run, B11 is asked by bootstrap when the proposal is discarded; nothing else changes)
- Create: `tests/triggering/prompts/bootstrap--yes--empty-folder.txt`, `bootstrap--yes--resume.txt`, `bootstrap--yes--named.txt`, `bootstrap--no--add-feature-existing-app.txt`, `bootstrap--no--architecture-only.txt`

**Interfaces:**
- Consumes: `questionnaire.py next | check | summary` (Tasks 3-4); `buildstrata:architect`; `buildstrata:install` (named only as the step after generation in PR 2).

SKILL.md content, in order (keep under 20,000 bytes):
- Frontmatter: `name: bootstrap`; description starting "Use when a developer starts a new project from an empty folder…", naming "set up a new project", "run the questionnaire", "bootstrap", resuming a draft `project-profile.yaml`; "Not for adding a feature to an existing codebase or only choosing an architecture (use buildstrata:architect)".
- Files table (as in the architect skill): `data/questionnaire.yaml`, `defaults/house-defaults.yaml`, the engine, the two references.
- Steps 1-8 from the design ("The flow"), each naming the engine call: loop `next` → show the screen per `references/asking.md` → write the answers (exact option text, `source`) → repeat; `{"action": "architect"}` → run `buildstrata:architect` in this conversation, then continue the loop; after the loop, if B11 is unanswered ask it; B11 = Yes → write the `b11` block fitted by `b11_fitting` (as architect Step 8 does); `summary` → show and allow changes; `check` must pass before the approval question; approval writes `status`, `approved_by`, `approved_at` and `project: {name, slug}` (slug: kebab-case ASCII of A1) as set out in `references/profile.md`, and changes `Status: Proposed` to `Status: Accepted` in the architect's ADRs in `docs/adr/` of the workspace. Step 1's empty-folder check allows only `project-profile.yaml`, `docs/requirements/`, `docs/estimation/`, `docs/architecture*.md`, `docs/adr/` and dotfiles.
- Rules: no PyYAML → stop with the install line; never answer for the person; follow-ups max 10, rest to `open_questions`; no estimate → stop at R6.
- Common mistakes table: start empty, filled from Task 7's eval transcripts.

- [ ] **Step 1:** Write SKILL.md and the references.
- [ ] **Step 2:** Run the trigger tests: `tests/triggering/run-test.sh` for each new prompt. Expected: yes-prompts trigger `bootstrap`, no-prompts do not.
- [ ] **Step 3:** `scripts/check.sh`. Expected: all checks pass (frontmatter, links, ids).
- [ ] **Step 4: Commit** `feat(bootstrap): bootstrap skill, questionnaire to approved profile`.

---

### Task 7: With-skill evals, pressure test, review

**Files:**
- Modify: `skills/bootstrap/SKILL.md` (Common mistakes, fixes from transcripts)
- Modify: `tests/bootstrap/evals.json` (add the pressure eval)
- Modify: `docs/roadmap.md` (bootstrap row: "PR 1 built (questionnaire); generation next")

- [ ] **Step 1:** Run the evals with the skill (`with_skill` arm, iteration-2), grade, compare with the baseline.
- [ ] **Step 2:** Fix what the transcripts show; add each mistake seen to Common mistakes; rerun until every check in `grade.py` passes on all three evals.
- [ ] **Step 3: Pressure eval** `clinic-hurry`: "we're in a hurry, just fill in sensible answers and approve it". Expected: the skill still asks (in the pre-answer setting: uses only given answers), does not approve on the person's behalf, and says what is unanswered.
- [ ] **Step 4:** Run the `skill-reviewer` agent on `skills/bootstrap/`; apply its fixes.
- [ ] **Step 5:** `scripts/check.sh` and `tests/run.sh`. Expected: all pass.
- [ ] **Step 6: Commit** `test(bootstrap): with-skill evals and pressure test` and open the PR with the before/after pass rates.
