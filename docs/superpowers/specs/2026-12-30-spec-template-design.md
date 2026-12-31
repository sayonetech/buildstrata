# `buildstrata:spec-template`: design

Date: 2026-12-30. Issue: #173 (skill 1 of 9). Format: [ADR 0049](../../adr/0049-feature-spec-format.md).

## Intent

Every later step of the feature workflow checks work against the spec's acceptance criteria:
- `plan-check` checks that the plan covers each criterion;
- `chrome-verify` and the `acceptance-criteria-tracer` agent check that each is met;
- `archive` folds them into the living specs.

`superpowers:brainstorming` writes the spec but gives it no criteria, states, roles or copy. This skill adds them to
that same file, in the form ADR 0049 fixes, and checks them with a script the later skills reuse. It comes first of the
nine because the others read what it writes.

## Goals

- A spec in `docs/superpowers/specs/` gains the ADR 0049 sections, written with the person before they approve it.
- `spec_check.py <spec>` reports, with no model involved, whether those sections are complete. It also lists the
  criteria as JSON for the later skills.
- A generated project's `build-feature` (step 2) and its CLAUDE.md send Claude to this skill at the right moment.

## Non-goals

- Running or changing brainstorming. Superpowers runs step 2; this skill only adds sections after it has the design.
- Judging quality: whether a criterion is really testable or a state is missing. The existing `spec-shape-reviewer`
  agent does that, and its checks stay as they are.
- Settling `Open:` lines. That is `buildstrata:discuss` (skill 2).
- A hook that runs the check automatically. The plugin has no hooks yet; `using-buildstrata` (skill 9) owns session
  wiring and can add it.

## Anti-goals

- Copying or rewording any Superpowers text, or editing its skills (#173, decision 7).
- A second spec file per feature (the maintainer chose one file, 2026-12-30).
- A heavy template that makes a one-line change need a page of headings.

## Constraints

- Standard-library Python for the script. It runs from the plugin's folder against a project's spec, so it needs
  nothing installed there; it is not copied into generated projects (#173: the nine skills ship with the plugin).
- `SKILL.md` under 20,000 bytes; tables in `references/`.
- Built test-first (`docs/contributing/writing-a-skill.md`): evals in `tests/spec-template/`, a run without the
  skill first, a pressure test, description tuning, then `skill-reviewer`.
- Nothing private; Kiro and spec-kit credited in ACKNOWLEDGMENTS.md, nothing copied.

## Approaches

1. **A plugin skill with a check script (chosen by the maintainer, 2026-12-30).** The skill holds the sections and
   the script checks them. Later skills reuse the script's JSON.
2. **The template only, no script.** Simpler, but `plan-check` would parse the criteria itself, and a spec without
   criteria would only surface at planning.
3. **Option 1 plus a plugin hook that runs the check on every save to `docs/superpowers/specs/`.** Deferred: the plugin
   has no hooks, and that wiring belongs to `using-buildstrata`.

Placement: our sections go into the spec brainstorming writes, not into a separate file (the maintainer chose this,
2026-12-30), so `superpowers:writing-plans` reads the criteria with no extra wiring.

## What gets built

### `skills/spec-template/`

- **`SKILL.md`.** Its description triggers "after `superpowers:brainstorming` has the design, before the spec goes to
  the person for approval", and also on writing or fixing a spec's acceptance criteria. It does not trigger on
  writing a plan, a requirement file or an ADR. Steps:
  1. Find the spec. Read the requirement where A6 keeps requirements (`docs/requirements/in-progress/`,
     `docs/REQUIREMENTS.md` or the tracker, as the project's `requirements-lifecycle` says); its id goes in
     `Requirement`. A bug fix with no requirement names its issue.
  2. Set `Touches:` with the person.
  3. Write the sections from `references/sections.md`, asking only what the design and the requirement don't answer.
  4. Settle every `Open:` line with the person before approval: one question at a time, each answer written where it
     belongs in the spec, replacing the line. When `buildstrata:discuss` exists, hand the open lines to it instead.
  5. Run `spec_check.py` and fix every problem.
  6. Hand back to brainstorming's own approval step.
- **`references/sections.md`.** The section list from ADR 0049, with one short example of each form (Given/When/Then
  and EARS) and of a dropped criterion.
- **`scripts/spec_check.py`.** Usage: `spec_check.py <spec.md>`. Exit 0 when complete, 1 with problems, 2 on bad
  usage. It prints one JSON object:

  ```json
  {"ok": false, "requirement": "requirements R4", "touches": ["UI", "API"],
   "criteria": [{"id": "AC-1", "form": "gwt", "text": "...", "dropped": false}],
   "open": ["Open: ..."], "problems": ["no Copy section (Touches: UI)"]}
  ```

  What it checks:
  - The sections are there, by heading name at any level, case-insensitive. The always sections are `Requirement`,
    `Acceptance criteria`, `Roles` and `Compliance`. `States` and `Copy` are needed when `Touches:` has `UI`, and
    `Eval plan` when it has `AI`.
  - `Requirement` names an id: `requirements <id>`, `REQ-<n>`, a tracker key (`ABC-123`) or an issue (`#123`, or a
    link to it). `Touches:` is there, with only `UI`, `API`, `data`, `AI` or `none`.
  - The criteria are numbered `AC-1` up with no gap and no repeat, counting dropped ones.
  - Each criterion that is not dropped is Given/When/Then (all three words, in that order) or one EARS sentence
    (`shall`, opening with The, When, While, If or Where, as ADR 0049 lists).
  - No `Open:` lines are left.

### Wiring into generated projects

- `templates/common/.claude/skills/build-feature/SKILL.md.tmpl` step 2 gets one line. After brainstorming has the
  design, `buildstrata:spec-template` adds the requirement, numbered criteria and the ADR 0049 sections, and
  `spec_check.py` passes before the person approves. A project without the plugin gets a fallback with the same
  sections, as the file's other steps have one.
- The generated CLAUDE.md's workflow lines name it the same way. Bootstrap's goldens are regenerated.
- `docs/workflow.md`: step 2 links ADR 0049. Step 2a (discuss) moves before step 2's approval gate, and its output
  becomes "the spec itself, each `Open:` line replaced by its answer" (no `...-decisions.md`). The lite line says the
  PR description links the spec.

### Tests

- `tests/spec-template/test_spec_check.py`: fixtures of complete and broken specs. One test for each problem the
  script reports, for both criterion forms, for dropped criteria, for headings at any level, and for the JSON shape.
- `tests/spec-template/evals.json`: two or three realistic prompts, each a design doc from brainstorming plus a
  requirement. Checks: the sections land in the same file, `spec_check.py` passes, no Superpowers text is changed.
  One pressure prompt: "skip the criteria, we're in a hurry".
- Description triggering prompts in `tests/triggering/`, as the other skills have.
- A bootstrap test that the generated `build-feature` names the skill in step 2.

### Lite track

A lite change still has its spec in `docs/superpowers/specs/`, as the generated `build-feature` says, with the same
sections kept short (`Roles: one role`, `Compliance: none`, two or three criteria). `docs/workflow.md`'s lite line,
which says the spec is in the PR description, is corrected to match: the PR description links the spec.

## Calls made while writing this (the maintainer can overturn them)

- The lite track keeps a spec file with the same, short sections.
- Accepted requirement ids, and an issue for a bug fix with no requirement.
- `Touches:` is required; `none` is allowed.
- The script runs from the plugin only.
- Open points are settled before approval, in the spec (the maintainer chose this, 2026-12-30); spec-template asks
  them until `discuss` is built.

## Left to the builder

- The exact problem messages, and the regular expressions behind them.
- How the fixture specs are laid out.
- How the CLAUDE.md line is worded within the template's current style.
