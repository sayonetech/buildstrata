# using-buildstrata eval notes

Fixture `project`: the plan-check `complete` project (a My bookings spec that touches UI and API, and its plan)
plus a profile (B2 multi-repo, B4 REST, C1 web, H5 after every testable feature). Runs with the skill read
SKILL.md as the SessionStart hook would inject it. Graded by `grade.py` (no model) from the reply in
`transcript.md`.

## Iteration 1 (2026-12-31, Sonnet)

| Eval | With skill | Without |
|---|---|---|
| plan-written | 2/2 | 1/2 |
| spec-approved | 2/2 | 1/2 |

Without the skill, both runs reviewed the plan well but named none of the steps (no plan-check, estimate, ui-spec
or api-contract). With the skill, both gave the routing order: ui-spec, then api-contract, then the plan, then
plan-check and estimate. The fixture has no `build-feature` skill, so both also sent the person to
`buildstrata:bootstrap` first, as the skill says to. The first run of `plan-written` with the skill reported a
transcript it had not written; it was rerun once. The grader first matched "estimate" inside "estimated"; it now
matches whole words, and the grades above are from the fixed grader.

Order: the SKILL.md was written before the runs without the skill.

## Triggering (2026-12-31)

1/1: `new-project` does not trigger it (that is `buildstrata:bootstrap`). The skill is injected by the hook in
generated projects, so triggering from the description is the fallback, not the main path.

## Windows

The hook is a bash script. Claude Code on Windows runs hooks through Git Bash, which it needs anyway, so there is
no separate PowerShell hook. `.gitattributes` keeps `hooks/**` at LF line endings.
