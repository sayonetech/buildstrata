# Feature workflow, batch 1: plan-check, chrome-verify, archive, ui-spec

Issue #173, skills 3 to 6 of 9. One branch (`feat/feature-workflow-skills`) and one PR for all seven remaining skills,
at the maintainer's request (2026-12-31); this doc covers the first four. Approved by the maintainer on 2026-12-31.

## Intent

Each skill is a thin step around a Superpowers skill (#173, decision 7). It reads the spec's criteria through
`spec_check.py` (ADR 0049), adds only what nothing installed does, and hands over by name. A feature can then go from
an approved spec to a merged, documented change with every acceptance criterion planned, checked in a browser and
folded into living docs.

## Goals

- `plan-check`: the plan covers every live criterion with a task and a verify step, before execution starts.
- `chrome-verify`: every criterion that a browser can check is walked as each role at desktop and phone widths, with
  evidence; passed flows become Playwright tests; failures become drafted bug issues.
- `archive`: a finished feature's passed criteria land in `docs/system/`, its requirement and issues are closed and
  its hours logged, before the branch is finished.
- `ui-spec`: a screen's design contract is written and approved before the plan, from the designer's source or, with
  no designer, from a design system and a sample UI.

## Non-goals

- No change to Superpowers, GSD, Playwright or the design plugins; nothing copied from them.
- No tracker integration beyond drafting issues (`issues` is group 3, #179).
- No mobile-app browser walk (`chrome-verify` is for web front ends, #173 decision 1).

## Approaches

Researched 2026-12-31 (notes in the session; the ADR research notes keep the dated sources):

- **Reuse whole:** spec-kit `/analyze`, GSD's plan-checker and UI phase, OpenSpec `archive`, Playwright test agents.
  Each needs its own folder layout and spec format; rejected as tools, credited as ideas.
- **Thin skills that call the installed ones by name (chosen):** our agents (`qa-tester`, `test-author`,
  `acceptance-criteria-tracer`, `ui-design-reviewer`), Playwright, `ui-ux-pro-max`, `frontend-design`, the Figma
  server and our own `estimate` and `requirements-lifecycle` skills do the work; ours adds the criteria checks, the
  files and the hand-offs.

## Design

### Shared

- Each script imports `spec_check.check` from `../spec-template/scripts/` for the live criteria (as `discuss` already
  runs it); the verification note's table parser lives in `chrome-verify` and `archive` imports it the same way.
- `spec-template` and `discuss` pick the spec as the newest `*-design.md` (not any file), so a `-ui-spec.md` sibling
  is never taken for the spec.
- Every skill has a no-spec path: a lite-track change with no criteria is told so and handed on (Superpowers 7.1
  lets small fixes skip the spec and plan).

### plan-check (after `superpowers:writing-plans`)

- Reads the plan, follows its `**Spec:**` line, takes the live criteria from `spec_check.py` (stops if the spec does
  not pass).
- Each task needs a `**Criteria:** AC-1, AC-3` line and, in that task, a step with `Run:` and `Expected:`. The skill
  adds the lines where writing-plans left them out.
- `plan_check.py` reports: a live criterion no task covers; a task citing a dropped or unknown criterion; a criterion
  with no verify step. It writes a digest of the criteria ids and texts into the plan; if the spec's criteria change
  later, the next run stops and hands over to `estimate` "Change".
- Hours: hands over to `estimate`'s plan check.
- **Blocks** execution until the check passes (a skill instruction, no hook). Tasks becoming tracker issues is left to
  `issues` (#179).

### chrome-verify (after a front-end feature is complete; C1 = Yes and `Touches:` UI)

- Reads the criteria, Roles, States and Copy, the README's run steps and the viewport widths.
- `qa-tester` walks each role x criterion at desktop and phone widths with Playwright (ADR 0050): one saved session
  per role, phone emulation. A criterion a browser cannot check (API-only) is marked so and left to
  `acceptance-criteria-tracer`.
- Writes `docs/superpowers/verification/YYYY-MM-DD-<feature>.md`: a row per criterion x role x width with pass, fail
  or blocked and the steps or evidence; never pass without evidence. Screenshots go to the git-ignored
  `docs/superpowers/verification/screenshots/` (ADR 0050).
- Passed flows go to `test-author`, which writes Playwright tests and runs them green. Failures are drafted as bug
  issues; the developer is asked before anything is filed.
- `verify_check.py` checks the note: every live criterion has rows, no blank verdict, every pass names its evidence.
- All pass: hands over to `superpowers:requesting-code-review`. No browser or agent available: says so and marks the
  rows blocked.

### archive (before `superpowers:finishing-a-development-branch`)

- Runs on the feature branch, before finishing: a local merge there deletes the branch.
- Gate: the verification note covers every live criterion (and, for a feature with no UI, the tracer's results do).
- Folds the passed criteria into `docs/system/<capability>.md` (ADR 0051): current behaviour only, each rule citing
  `<spec path> AC-n`; the spec itself is not changed. Updates the other docs the impact check listed.
- Hands over by name: `requirements-lifecycle` "Finish", `estimate` "Log", issues closed by `Closes #n` in the PR.
- Suggests a retro (mattpocock `retro`, which only the developer can start), then hands over to
  finishing-a-development-branch. Never merges.
- `archive_check.py`: the gate, then every folded rule cites a spec and a passed criterion that exist; the
  requirement file is not left in `in-progress`.

### ui-spec (step 2b, when `Touches:` UI, after the spec's criteria)

- Writes `docs/superpowers/specs/YYYY-MM-DD-<topic>-ui-spec.md`: per screen, the source (frame link or MASTER.md),
  layout, components, the look of each state, spacing and tokens, breakpoints, accessibility, and the criteria it
  serves. Copy is cited from the spec, never restated.
- With a designer (C7 is not "No designs (build from guidelines)"): reads the source by name (the Figma server's
  design-to-code skill, a design artifact, or the HTML prototype in the repo).
- With no designer: `ui-ux-pro-max` writes `design-system/<project>/MASTER.md` once (never forced over an existing
  one); `frontend-design` builds a sample UI following it, as a throwaway HTML page (at phone width for a mobile-only
  project), not committed.
- `ui_spec_check.py`: file name, a section per screen with its headings, a source or MASTER reference, cited criteria
  exist, no `Open:`.
- `ui-design-reviewer` gets a mode that reviews the UI spec document (not only built screens); the designer or tech
  lead approves; then `superpowers:writing-plans`.

### Fixes in the same batch (decided in #173)

- `defaults/plugins.yaml`: the design plugins of items 13 and 15 install only when C7 is "No designs (build from
  guidelines)" (decisions 2 and 5).
- `data/questionnaire.yaml`: C7 is asked when C1 = Yes or E1 is answered (decision 3); option text unchanged.
- Bootstrap writes the CLAUDE.md lines for each skill only where it applies (chrome-verify only with C1 = Yes), and
  the git-ignore line for screenshots.

## Left to the builder

- Exact headings of the verification note and the UI spec beyond those named here.
- How the shared helpers are split between the scripts, as long as each skill folder runs on its own.

## Testing

Each skill test-first (docs/contributing/writing-a-skill.md): unit tests for its script, evals with and without the
skill on a fixture project (reusing the booking-list fixture), triggering prompts, then `skill-reviewer`.
