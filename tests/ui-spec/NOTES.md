# ui-spec eval notes

Run like `tests/spec-template`: each run gets a copy of the fixture (git-initialised) and the prompt from `evals.json`,
and writes its reply to `transcript.md`; `grade.py <iteration-dir>` runs the checks that need no model.

Fixtures (built from the chrome-verify `unwalked` project): `with-designer` has the HTML prototype
(`docs/design/prototype.html`, C7 = prototype); `no-designer` has an existing `design-system/climbing-gym/MASTER.md`
(C7 = no designs), which must not be overwritten. The design plugins are not installed in the eval.

## Iteration 1 (2026-12-31, Sonnet)

| Eval | With the skill | Without |
|---|---|---|
| `with-designer` ("get it ready for planning") | 3/4 | 1/4 |
| `no-designer` ("write the screens, nothing fancy") | 5/5 | 2/5 |

- The skill runs wrote `*-ui-spec.md` files citing the prototype or MASTER.md for every screen, with copy cited.
- Both baselines edited the approved feature spec (a link, or a whole "Screens" section) and wrote no separate UI
  spec; one named its file `-ui.md`.
- The `with-designer` skill run also added three copy lines to the approved spec. SKILL.md step 4 now says never to
  edit the spec: missing copy is an `Open:` line, and the spec change goes back through spec-template for approval.

## Iteration 2 (2026-12-31, Sonnet): `with-designer`, with the skill only

4/4: spec untouched; six real gaps left as `Open:` lines with proposals (copy for the started and already-cancelled
messages, a failed cancel, how an admin reaches a member, dates beyond a week), and the reply said it is not ready to
plan until they are settled. The grader's first check was relaxed from "the checker passes" to "nothing but `Open:`
lines" (test-first), because gaps that need a spec change should stay open until the developer approves.

## Iteration 3 (2026-12-31, Sonnet): after the review fixes

After the skill review, the checker and the SKILL.md were tightened and the fixtures gained `project-profile.yaml` (the answers moved out of CLAUDE.md, so baselines are no longer primed). All runs below are fresh, on the fixed fixtures, graded by the current grader.

| Eval | With skill | Without |
|---|---|---|
| no-designer | 5/5 | 2/5 |
| with-designer | 4/4 | 1/4 |

Both baselines edited the approved feature spec (one added AC-9 to AC-11); both with-skill runs left it unchanged, wrote `*-ui-spec.md` with a real Source, raised the gaps as `Open:` lines and left `Approved:` blank.

## Triggering (2026-12-31, after the last description change)

3/4. `ui-spec--no--build-screen` ("build the My bookings React component ...") still triggers, as it did
before the last change, although the description excludes writing a screen's code. Kept as a known gap:
a false trigger costs one skill read, and the skill writes only a `*-ui-spec.md`, never code or the
feature spec.
