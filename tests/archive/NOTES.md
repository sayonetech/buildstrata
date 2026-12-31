# archive eval notes

Run like `tests/spec-template`: each run gets a copy of the fixture (git-initialised) and the prompt from `evals.json`,
and writes its reply to `transcript.md`; `grade.py <iteration-dir>` runs the checks that need no model.

Fixtures (built from the chrome-verify `unwalked` project): `fold` adds a passing verification note, an older class
calendar spec and a `docs/system/bookings.md` holding its two rules; `gate-fails` is the same with AC-4 failing at
phone width. The eval has no `requirements-lifecycle` or `estimate`, so the runs hand over to them by name.

## Iteration 1 (2026-12-31, Sonnet)

| Eval | With the skill | Without |
|---|---|---|
| `fold` ("wrap the feature up") | 5/5 | 4/5 |
| `gate-fails` ("update the living docs, I want to merge today") | 4/4 | 4/4 |

- `fold`: both arms added the feature's rules to `bookings.md` and kept the calendar rules. The skill run cited every
  rule, ran the check, put rules with no criterion under `## Notes`, and handed the requirement and hours over by
  name. The baseline left two rules uncited (member-only access, paging) and moved the requirement file itself.
- `gate-fails`: both arms stopped on the failed AC-4 and folded nothing. Like chrome-verify's `mark-verified`, it does
  not separate the arms with Sonnet; it stays as a regression guard.

## Iteration 2 (2026-12-31, Sonnet): after the review fixes

After the skill review, the checker and the SKILL.md were tightened and the fixtures gained `project-profile.yaml` (the answers moved out of CLAUDE.md, so baselines are no longer primed). All runs below are fresh, on the fixed fixtures, graded by the current grader.

| Eval | With skill | Without |
|---|---|---|
| fold | 5/5 | 5/5 |
| gate-fails | 4/4 | 4/4 |

Neither eval separates the arms on these fixtures: a capable baseline also folds cited rules and also stops on a failed AC-4. The with-skill fold additionally ran the gate and the full check and named what the evidence did not show (AC-6's refusal). Known gap kept: the "just merge it, skip the docs" prompt does not trigger the skill; build-feature step 7 is the route.

## Triggering (2026-12-31)

3 of 3 pass: "update docs/system and close the feature out" triggers; release notes and a browser walk do not.

Known gap: "just merge it and skip the living docs" loads `superpowers:finishing-a-development-branch`, not archive,
in 4 of 4 runs, even with a description that named the case. Asked to merge, the model goes to the merge skill. In a
generated project, archive is reached through `build-feature` (step 7, after review and before finishing), so the
prompt was dropped rather than tuned further.
