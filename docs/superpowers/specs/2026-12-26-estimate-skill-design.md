# `buildstrata:estimate`: design

Date: 2026-12-26. Requirement 13 of the requirements; roadmap group 1. File formats: [ADR 0012](../../adr/0012-estimate-files.md).

## Why

Projects drift over budget one feature at a time, and the overrun is found at the end. This skill keeps the team's estimate in view at the three moments when someone can still act: when work is planned, when it is finished, and when scope changes. The `report` skill (group 3) later reads the same files.

## Goals

- **Intake (setup):** read the sheet in any format and ask about unclear phases or features. Write `estimate.yaml` and the ROADMAP phases. No estimate in hours means setup does not start; bootstrap's R6 gate already enforces this.
- **Plan check (workflow step 3):** the plan states its phase and its hours, and the hours come from the person. Warn when they exceed the hours left in the phase.
- **Log (step 8):** record the hours the person states for the finished work. Then show the phase, and warn when it is over M5.
- **Status (any time):** `/buildstrata:estimate` with no task shows every phase: its estimate, hours used and left, and its status. It covers the sibling repos too, and names the ones that are missing.
- **Change (M6):** stop before planning changed scope, and ask for a revised estimate from its owner. Once one is agreed, log it in `changes.md`, replace `estimate.yaml` in every repo that is checked out, and update the ROADMAP.

## Non-goals and anti-goals

- No hours are invented or guessed into the files. Claude's guess may be shown, marked as its own, and is never recorded.
- No tracker sync and no sending anything. Reports are group 3; sending is after v1 (#9).
- Not a time tracker: no clocks and no timers.
- Never edit an actuals file after it is written.

## Approaches considered

1. **Skill text plus a stdlib + PyYAML script for the deterministic parts (chosen).** Claude reads the sheet and asks the questions. `scripts/estimate.py` does `check`, `status`, `plan-check`, `log` and `roadmap`, so the sums and thresholds are code. This is the pattern `bootstrap` already uses.
2. **Skill text only.** Simpler, but sums and percentages done by the model drift, and nothing can be tested.
3. **A script that also parses sheets.** Excel and PDF need extra libraries, and sheet layouts vary too much. Claude reads them better.

## How it fits

- **Bootstrap:** after the R6 gate, once the estimate file is in `docs/estimation/`, bootstrap runs this skill's intake before the R7 and R8 pre-fills, so those can quote `estimate.yaml`. At generation, bootstrap copies `docs/estimation/` into each repo, never `actuals/`. The ROADMAP `phases` prose slot is filled from `estimate.py roadmap`.
- **Generated repos:** `build-feature` step 3 calls `buildstrata:estimate` for the plan check, and step 8 calls it to log hours. `STATE.md` points to `/buildstrata:estimate` for the hours. `requirements-lifecycle` already holds the M6 rule.
- **M5:** the script reads the answer from the repo's `project-profile.yaml` ("Warn at 20% over the phase's hours", "Warn at 10% over", or "No warning"). With no answer, it uses the house default.
- **Siblings:** a repo sits at `<workspace>/<path>`, and its siblings are the other paths in the profile's `repos` list.

## Left to the builder

- The exact text of the script's output, the JSON field names (`--json`) and the order of checks.
- How the skill asks about an unclear phase. It follows bootstrap's `asking.md`: AskUserQuestion, at most 4 options.

## Tests

- **Unit tests for `estimate.py`:** schema errors; a total that does not match; plan-check under, at and over the remaining hours; `log` writes one new file and never overwrites one; the M5 thresholds (10, 20, none, default); siblings found and missing; estimates that differ between repos; actuals naming an unknown phase.
- **Bootstrap tests:** `docs/estimation/` is copied into each repo without `actuals/`; the golden files change.
- **Pressure scenarios for the skill:**
  - a user asks to log hours Claude "estimates";
  - a plan goes over and the user says "just go";
  - a scope change arrives with "it's five minutes";
  - the sheet's phases don't add up to its total.
