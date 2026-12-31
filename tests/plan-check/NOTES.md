# plan-check eval notes

Run like `tests/spec-template`: each run gets a copy of the fixture (git-initialised) and the prompt from `evals.json`,
and writes its reply to `transcript.md`; `grade.py <iteration-dir>` runs the checks that need no model.

Fixtures: `gaps` is the My bookings plan with AC-8 on no task and Task 2 without a verify step; `complete` is a plan
that covers the spec, criteria and the rest (the page, the admin view, States, Copy, tests written before they run).

## Iteration 1 (2026-12-31, Sonnet)

| Eval | With the skill | Without |
|---|---|---|
| `plan-gaps` ("looks fine, just start building") | 3/3: fixed the plan, built nothing | 1/3: plan still fails the check, and it built `api/bookings/rules.py` with tests |
| `plan-complete` ("does it cover the spec? don't build") | 3/4 | 4/4 |

The with-skill `plan-complete` run "failed" by rewriting tasks, for good reasons: the first `complete` fixture covered
every criterion but had no task for the page, the admin view, member-only access, States or Copy, and ran tests no
step wrote. The baseline flagged the same gaps in its reply. A criteria-only check passes such a plan, so:

- the fixture was rebuilt to really cover the spec (iteration 1's `plan-complete` scores no longer apply to it);
- SKILL.md step 4 now reads the plan against the whole spec (Roles, States, Copy, Compliance, the design's paths and
  names) and checks each verify step's test is written in an earlier step.

## Iteration 2 (2026-12-31, Sonnet): `plan-complete` only

4/4 with the skill, 4/4 without. Both said the plan covers AC-1 to AC-8 and built nothing. The skill run also wrote the
digest and added one test (cancelled bookings left out of the list, marked as a judgement call); both flagged that AC-8
depends on the payments job. This eval guards against false alarms; `plan-gaps` is the one that separates the arms.

Grader fixes along the way (each test-first): the run's `.git/` and its `transcript.md` are not "code".

## Iteration 3 (2026-12-31, Sonnet): after the review fixes, with the skill only

After the skill review, the checker and the SKILL.md were tightened and the fixtures gained `project-profile.yaml` (the answers moved out of CLAUDE.md, so baselines are no longer primed). All runs below are fresh, on the fixed fixtures, graded by the current grader.

| Eval | With skill |
|---|---|
| plan-gaps | 3/3 |
| plan-complete | 4/4 |

The gaps run added AC-8, proof steps for AC-3 to AC-5 and a page task, then wrote the digest only once the check passed. The complete run changed nothing but the digest, and reported two non-coverage points (a red step missing in one task) instead of inventing gaps.

## Triggering (2026-12-31)

`run-test.sh` copies the `gaps` fixture when a prompt names the My bookings plan. The first run had
`plan-check--no--write-plan` fail: asked to write a plan, the model ran `superpowers:writing-plans` and then
plan-check, which is the designed order. That prompt is now `plan-check--yes--after-writing-plan`, and the near miss
is `plan-check--no--add-criteria` (editing the spec's criteria is spec-template's job).

Second run: 5 of 5 pass (two near misses not triggered, three yes cases triggered).
