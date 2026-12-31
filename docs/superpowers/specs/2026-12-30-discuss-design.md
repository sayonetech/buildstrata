# `buildstrata:discuss`: design

Date: 2026-12-30. Issue: #173 (skill 2 of 9). Builds on [ADR 0049](../../adr/0049-feature-spec-format.md) decision 6
and `buildstrata:spec-template` (PR #177). Approved by the maintainer on 2026-12-30.

## Intent

A spec is only as good as the questions someone thought to ask. `spec-template` already asks the `Open:` points it
writes, one at a time. What is missing is *finding* them: in the spec-template evals, the gaps that mattered (a
payments job that might refund a late cancellation, cancelling twice, whose clock decides "late") came up by chance.
`discuss` finds the gray areas in a spec with a fixed list of the usual gaps, writes each as an `Open:` line, and
settles them with the person before approval. Each answer replaces its line, so the feature keeps one file.

## Goals

- Given a spec with ADR 0049 sections, find the gaps a builder would otherwise guess at, using
  `references/gray-areas.md` and the requirement's source documents.
- Skip what is already decided: in the spec, the requirement, an ADR or `CLAUDE.md`.
- Ask the rest one at a time and write each answer in place; `spec_check.py` then reports nothing open.

## Non-goals

- Design questions before a spec exists: `superpowers:brainstorming` asks those.
- Writing the ADR 0049 sections: `spec-template` does that, then hands the open points here.
- Judging criterion quality: the `spec-shape-reviewer` agent.
- A new script or a hook. Finding a gap is judgement; the "nothing left open" check is `spec-template`'s
  `spec_check.py`.

## Anti-goals

- Asking a list of questions at once, or asking what the spec already answers.
- Answering a gray area without asking, or presenting Claude's choice as the person's decision.
- A separate decisions file, or edits to brainstorming's own sections.
- Marking the spec approved.

## Approaches

1. **A skill plus a reference list of usual gaps (chosen).** Thin; the model applies the list with judgement; the
   final check reuses `spec_check.py`.
2. **A script that scans for gaps by keyword.** Rejected: a keyword scan cannot tell a decided point from an open one,
   and would raise noise.
3. **Wrap GSD's `discuss-phase` by name.** Rejected: it needs GSD's runtime and phase layout and writes a separate
   `CONTEXT.md`, which ADR 0049 rules out. Its ideas are borrowed (skip what is decided, park scope creep as
   "later") and credited.
4. **Drop `discuss` and add the list to `spec-template`.** Rejected by the maintainer on 2026-12-30: #173 keeps nine
   skills.

## What gets built

- `skills/discuss/SKILL.md`. Trigger: after `spec-template` has added its sections, when a spec has `Open:` lines, or
  when asked what a spec is missing; not before a spec exists. Steps:
  1. Read the spec, the requirement's source documents, the project's ADRs and `CLAUDE.md`.
  2. Walk `references/gray-areas.md`; for each gap the spec does not answer, write an `Open:` line where its answer
     belongs.
  3. Ask them one at a time: AskUserQuestion with the recommended answer first, marked "(Recommended)"; plain text when
     it is not available. "Your call" means decide and mark `(Claude's call)`.
  4. Replace each `Open:` line with its answer in place. Something out of scope goes to a `Later` section the skill
     adds; brainstorming's sections are not edited.
  5. Run `spec_check.py` (from `spec-template`'s folder) until it reports no open point; hand back for approval.
- `skills/discuss/references/gray-areas.md`: the list, each with the question it raises and an example: who may do
  what; time, time zones and deadlines; money, refunds and credits; errors, retries and timeouts; limits, sizes and
  paging; doing it twice or at the same time; keeping, exporting and deleting data, personal data; other jobs, emails
  and systems the change touches; UI states; AI failure and fallback.
- `spec-template` step 4 hands the open points to `buildstrata:discuss` (no "if installed": both ship in the plugin).
- Generated projects: `build-feature` step 2 and the README guide name `discuss` after `spec-template`; goldens
  regenerated. `docs/workflow.md` row 2a already names it.

## Tests

Test-first, as `docs/contributing/writing-a-skill.md` says:

- `tests/discuss/evals.json` with fixtures:
  - a spec with planted gaps (it finds them);
  - a complete spec (it asks nothing new);
  - "don't ask me anything, just decide" (decides, marks `(Claude's call)`, does not approve);
  - each run without the skill first.
- `tests/discuss/grade.py`: one spec file; brainstorming's sections unchanged; `spec_check.py` passes; nothing marked
  approved; the planted gaps appear in the transcript's questions.
- Triggering prompts, `yes` and near-miss `no`.
- A bootstrap test that `build-feature` step 2 names `discuss`.

## Calls made (the builder's, marked)

- The `Later` section name, and that `spec_check.py` ignores it. (my call)
- `discuss` reuses `spec_check.py` by path rather than copying it. (my call)
