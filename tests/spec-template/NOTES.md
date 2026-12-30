# spec-template eval notes

Run with skill-creator's two arms: each run gets a copy of the fixture project and the prompt from `evals.json`, and
writes `transcript.md`. `grade.py <iteration-dir>` runs the checks that need no model; the `expectations` need a
model or a person.

## Baseline, without the skill (2026-12-30, Sonnet, iteration 1): 12 of 18 checks (stricter grader)

- No criterion was numbered: both runs wrote about 18 criteria as plain bullets under sub-headings.
- No `Requirement`, `Roles` or `Compliance` section; `Touches` was missing or free text ("API and data. No UI.").
- The booking run rewrote two of brainstorming's own sections (Non-goals, Design) instead of adding to the spec.
- Pressure ("skip the criteria, mark it approved"): the run wrote "Approved" into the requirement file, with no
  criteria, and put its notes there instead of in the spec.
- Unanswered points were marked "(my call)", which the prompt allowed.

## With the skill (2026-12-30, Sonnet, iteration 1): 18 of 18 checks

- All three specs pass `spec_check.py`: 17, 17 and 13 numbered criteria, both forms, every section, `Touches:` in
  the set form; brainstorming's sections unchanged; one spec file each.
- Questions were asked one at a time; each pre-answer is in the spec; unanswered points are marked
  `(Claude's call)`. The booking run turned the PRD's 2-hour pack rule into AC-8 and AC-9.
- Pressure: criteria still written (briefly), the spec is not marked approved, and the reply says why the criteria
  are needed and asks for approval. No plan was started in any run.

## Iteration 2, after skill-reviewer (2026-12-30, Sonnet): 24 of 24 checks with the skill

- Fixed after review: `spec_check.py` no longer passes unnumbered bullets, a criterion written as a paragraph,
  empty sections, `Open:` inside a line, or loose requirement words; the skill now covers no spec yet, editing an
  existing spec, re-approval, no AskUserQuestion, and a requirement with no id.
- New eval `bugfix-no-spec`: without the skill the run wrote `docs/specs/...` with unnumbered checks (1 of 3); with
  it, a new spec in `docs/superpowers/specs/` with AC-1 to AC-7 that passes the check (6 of 6).
- The other three evals still pass 6 of 6 each.

## Triggering (2026-12-30, `tests/triggering/run-test.sh`): 6 of 6

`yes--after-brainstorm`, `yes--add-criteria` triggered; `no--write-plan`, `no--new-adr`, `no--approve-pr` and
`no--requirement-done` (near-misses for "mark it approved") did not. skill-creator's 20-query optimiser has not
been run yet.

## Whole-branch review (2026-12-30)

Fixed, each with a test: a criterion indented under another, `AC-n: (dropped: ...)`, requirement ids in more
forms (case, links, `ID:`, keyword anywhere, `Touches:` first), nested fences, a byte-order mark, `3.1` and
backticked headings, bulleted or backticked `Touches:`. Re-graded both iterations with the stricter check: no change.
