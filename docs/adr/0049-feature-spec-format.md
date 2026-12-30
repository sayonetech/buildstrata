# 0049: What a feature spec adds to the Superpowers design doc

- Status: Accepted
- Date: 2026-12-30
- Issue: [#173](https://github.com/sayonetech/buildstrata/issues/173)
- Research: [2026-12-30-feature-spec-format](../research/2026-12-30-feature-spec-format.md)

## Context

`superpowers:brainstorming` writes each feature's spec to `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md`. The
spec covers intent, goals, constraints, approaches and what is left to the builder, but no acceptance criteria,
states, roles or copy. The later steps need those. `plan-check` checks that the plan covers each criterion;
`chrome-verify` and the `acceptance-criteria-tracer` agent check that each is met. `buildstrata:spec-template` adds
them to that same file, and Superpowers is not changed (#173, decision 7). A script, `spec_check.py`, checks the
added sections, and the later skills read the criteria through it. This ADR fixes their form.

## Decision

1. **The spec gets a `Requirement` section:** the requirement's id as its source gives it (ADR 0044: `requirements R4`,
   or a tracker key such as `PROJ-123`), or the next free `REQ-<n>` (`requirements-lifecycle`), and its text copied
   exactly. A bug fix with no requirement names its issue (`#123` or the issue's link) instead.
2. **The spec gets a `Touches:` line:** any of `UI`, `API`, `data`, `AI`, or `none` (infra, CI or docs). It is always
   there, and decides which sections are needed (5).
3. **Acceptance criteria are numbered `AC-1`, `AC-2`, ...** inside the spec. Plans, verification notes and tests cite
   them as `AC-<n>` with the spec's path. An approved criterion keeps its number: a new one takes the next number, and
   a dropped one stays as `AC-<n> (dropped: <why>)`.
4. **Each criterion has one of two forms:**
   - Given/When/Then, for something a person does and sees.
   - One EARS sentence, for a rule that always holds, an error, or API behaviour: `The system shall ...`,
     `When ..., the system shall ...`, `While ..., the system shall ...`, `If ..., then the system shall ...`,
     `Where ..., the system shall ...`.
5. **Sections:**
   - Always: `Requirement`, `Acceptance criteria`, `Roles` (who uses it and what each may do, or "one role") and
     `Compliance` (may say "none").
   - With `UI`: `States` (empty, loading, error, many items) and `Copy` (the exact text).
   - With `AI`: `Eval plan` (inputs, the bar to pass, how it is scored).
6. **Gray areas are `Open:` lines, settled before approval, in the spec.** A spec with any left is not ready for
   approval. `buildstrata:discuss` asks them; until it is built, `spec-template` asks them itself, one at a time. Each
   answer replaces its `Open:` line where it belongs in the spec, so a feature keeps one file (no separate decisions
   file). The maintainer chose this on 2026-12-30.

The maintainer accepted this on 2026-12-30.

## Options considered

- **EARS only, as Kiro uses:** the most uniform for a script. Rejected because a person approving a screen flow reads
  Given/When/Then more easily; spec-kit and Gherkin use it for user scenarios.
- **Given/When/Then only, as spec-kit uses:** rejected for rules and API behaviour, where a Given has to be made up.
- **Both, one form per criterion (chosen).**

## Consequences

- `spec_check.py` can check a spec without a model: the sections, the `AC-<n>` numbering, each criterion's form, and
  no `Open:` lines left. `plan-check` and `chrome-verify` read the criteria from its output.
- Superpowers' design doc keeps all its own content; the sections are added to it.
- Ideas from Kiro (EARS) and spec-kit (numbered items, an inline marker for unclear points) are credited in
  ACKNOWLEDGMENTS.md; nothing is copied from either.
