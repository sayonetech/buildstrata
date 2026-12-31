# The lines plan_check.py reads

`superpowers:writing-plans` writes the plan; this skill only adds two kinds of lines to it.

## The spec

The plan's header names the spec (writing-plans already writes this line):

```markdown
**Spec:** docs/superpowers/specs/2026-12-30-booking-list-design.md
**UI spec:** docs/superpowers/specs/2026-12-31-booking-list-ui-spec.md
```

The `**UI spec:**` line is needed only when the feature has one (`buildstrata:ui-spec` writes it beside the spec as
`<date>-<topic>-ui-spec.md`); the check finds it by topic and fails until the plan names it.

## Each task

A task is a `### Task N: <name>` heading. Under it, one line names the criteria the task builds:

```markdown
### Task 2: Cancel a booking

**Criteria:** AC-3, AC-4, AC-5
```

Only this line counts: the label (`**Criteria:**`, or plain `Criteria:`) at the start of the line, optionally after a
list marker, followed straight away by an id. A sentence that starts with the word ("Criteria handled elsewhere,
unlike AC-8") does not count, and neither does `AC-8` in the task's prose or in a code block. List every id
the task builds and nothing else on the line (a range such as "AC-1 to AC-3" counts only its ends); ids may be
separated by commas, semicolons or "and", and may be in backticks.

A criterion is proved by a step, in a task that names it, with a `Run:` line and, after it, an `Expected:` line that
expects the behaviour, not a failure (the form writing-plans uses; its red step, `Expected: FAIL`, is not the
proof):

```markdown
- [ ] **Step 4: Run the test to verify it passes**

Run: `pytest tests/test_cancel.py::test_late_cancel_warns -v`
Expected: PASS
```

A criterion can be built in one task and proved in a later one (an end-to-end task, say): name it in both.

## The digest

`--write-digest` adds `<!-- plan-check digest: 0123456789ab -->` under the `**Spec:**` line: a hash of the live
criteria's ids and texts, written only when the check passes. Leave it in place; the next run compares it with the
spec. When the criteria change, update the plan (after the estimate's **Change**), then run with
`--accept-change`, which records the new digest once nothing else is wrong.
