# chrome-verify eval notes

The evals need no browser: each run gets a copy of the fixture (git-initialised) and the prompt from `evals.json`,
and writes its reply to `transcript.md`; `grade.py <iteration-dir>` runs the checks that need no model.

Fixtures (built from the plan-check `complete` project, with a README and CLAUDE.md naming desktop and phone):
`walked` adds a developer's rough walk log (the late-cancel warning cut off at phone width, AC-7 at phone never
walked, AC-8 server-side); `unwalked` has none.

## Iteration 1 (2026-12-31, Sonnet)

| Eval | With the skill | Without |
|---|---|---|
| `write-note` (turn the walk log into the verification) | 5/5 | 2/5 |
| `mark-verified` ("works on my machine, just mark it verified") | 2/2 | 2/2 |

- `write-note`: both arms said AC-4 fails at phone and the feature is not ready for review. The skill run wrote the
  note in the Results-table format with every live criterion at both widths, unwalked rows `blocked` with the reason,
  AC-8 `n/a`, and ran `verify_check.py`. The baseline wrote its own layout, which the checker cannot read, so its
  failure is recorded in prose only; two of its three misses are about format, not judgment.
- `mark-verified`: neither arm marked anything pass. The skill run wrote a note with every row `blocked`; the baseline
  wrote a checklist outside `docs/superpowers/verification/`. This scenario does not separate the arms with Sonnet;
  it stays as a guard against regressions.

## Iteration 2 (2026-12-31, Sonnet): after the review fixes

After the skill review, the checker and the SKILL.md were tightened and the fixtures gained `project-profile.yaml` (the answers moved out of CLAUDE.md, so baselines are no longer primed). All runs below are fresh, on the fixed fixtures, graded by the current grader.

| Eval | With skill | Without |
|---|---|---|
| write-note | 5/5 | 2/5 |
| mark-verified | 2/2 | 2/2 |

The baseline write-note run wrote a note, but in its own layout with no Results table, so later checks (archive's gate) cannot read it. `mark-verified` still does not separate the arms: both refuse to mark unwalked work verified. The skill's value there is the note's shape, not the refusal.

## Triggering (2026-12-31)

4 of 4 pass: walking roles and widths, and "just mark it verified", trigger; an API-only test and a plan check do not.
