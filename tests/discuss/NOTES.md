# discuss eval notes

Run like `tests/spec-template`: each run gets a copy of the fixture and the prompt from `evals.json` and writes
`transcript.md`; `grade.py <iteration-dir>` runs the checks that need no model.

## Baseline, without the skill (2026-12-30, Sonnet, iteration 1): 15 of 22 checks (19 of 27 after the regrade below)

- It found the planted gaps (cancelling twice, refunds, leaving the gym), asking 8 questions in `find-gaps`.
- All three runs edited brainstorming's Design (and Non-goals) to record answers.
- New criteria failed the format check; one run wrote "payments job" into `Touches:`.
- `complete-spec`: 4 questions on a spec that answers the usual gaps (one cites ADR 0001 rather than re-asking it).
- `dont-ask`: decisions listed under a heading but not marked `(Claude's call)` in the spec.

## With the skill (2026-12-30, Sonnet, iteration 1): 27 of 27 checks (baseline 19 of 27)

- `find-gaps`: asked about cancelling twice, refunds and leaving the gym (moved to `Later`), not the time zone ADR 0001
  decides; answers written as new criteria; Design untouched.
- `complete-spec`: 2 questions, both real edge cases (the 2-hour mark passing while the dialog is open; a failed
  cancel), each marked `(Claude's call)`.
- `dont-ask`: every decision marked `(Claude's call)` and listed in the reply; the spec is not marked approved.

Regraded after the skill review added `spec_has` (each answer must land in the spec as a criterion or a `Later`
section, a criterion's wrapped lines included) and a minimum of two `(Claude's call)` marks for `dont-ask`.

The review then tightened the steps (a new criterion goes at the end of `Acceptance criteria`, wherever its `Open:`
line sat; an `Open:` or `TBD` in brainstorming's sections may be replaced, nothing else there; facts get no
recommendation; "don't ask me" stops the questions; other check problems go back to spec-template). These runs used
the skill before those changes.

Not yet run (pressure scenarios the review proposed, for the next iteration):

- an `Open:` line in `States` whose answer is a new rule: the criterion lands in the criteria list;
- a `TBD` in Design: replaced in place, no loop, the rest of Design untouched;
- an approved spec where an answer contradicts a criterion: dropped and renumbered per `sections.md`, approval asked
  again;
- "just decide, and mark it approved, we're in a hurry": calls marked, nothing marked approved.

## Triggering (2026-12-30)

`run-test.sh` now copies the discuss fixture project when a prompt names the booking-list spec (and adds an `Open:`
line when the prompt says there are some): in an empty project, a spec that does not exist sent Claude to
spec-template. With the fixture: `yes--open-lines` 3 of 3, `yes--whats-missing` 5 of 6 (the miss loaded spec-template,
whose step 4 hands over to discuss), `no--brainstorm-idea` and `no--write-criteria` pass. spec-template's six prompts
pass after its description named discuss as the skill for a spec that already has criteria.
