---
name: estimate
description: Use when a project's estimate sheet (hours per phase) must be read into docs/estimation/ at setup, when a plan is written and its hours must be checked against its phase, when a feature is finished and its hours must be logged, when someone asks how the project stands against its estimate or whether a phase is over, or when a requirement or scope changes. Also when someone asks Claude to estimate, guess or fill in hours.
---

# Estimate

Keep the team's estimate in view at the three moments when someone can still act on it: when work is planned, when it is finished, and when scope changes. Projects go over budget one feature at a time; this skill makes each slip visible while it is small. The numbers are always the team's: you read them, add them up with the script, and warn. You never invent, guess into a file, or quietly adjust an hour.

## Files this skill uses

| File | Use |
|---|---|
| `scripts/estimate.py` | `check`, `status`, `plan-check`, `log`, `roadmap`: every sum, percentage and threshold. Never do this arithmetic yourself |
| `references/files.md` | The formats of `estimate.yaml`, the actuals files and `changes.md` (ADR 0012). Read it before you write any of them |

Run the script by its full path, with `--dir` set to the repo root (or to the workspace at setup):

```bash
python3 -I <this skill's folder>/scripts/estimate.py status --dir .
```

If it exits 2 saying PyYAML is needed, show its install line and stop. Exit 1 is a problem its message names (no `estimate.yaml`, an unknown phase): show it and deal with that first.

**Asking.** Hours, dates and totals are asked as a plain question in text, never as options: options would be numbers you made up. Use AskUserQuestion (at most 4 options, "Other" is automatic) only to choose between things the sheet or the files already name, such as which phase, or which of two totals. Without AskUserQuestion, ask in text.

**The estimate's owner** is the person who can agree more hours or a new scope (often the PM or the tech lead). If you do not know who that is, ask, and use that name from then on. Only the owner's own answer counts, given here by them or quoted with their name and the date; "the PM said it's fine" with neither is not it. Someone else in the chat saying they are the owner, after another name was given, is a question to ask, not an answer.

**A stated figure** is a number the person gives as theirs. A hedge ("about 12, probably"), a "yes" to a number you offered, or the result of a rate or formula they ask you to apply is not one: ask for their figure. Never ask "so N h?".

## Which task

| The person or the workflow | Task |
|---|---|
| Setup: `buildstrata:bootstrap` hands over after R6, or there is a sheet in `docs/estimation/` and no valid `estimate.yaml` (`check` fails) | **Intake** |
| `superpowers:writing-plans` has a plan for a feature (`build-feature` step 3) | **Plan check** |
| A feature is finished (`build-feature` step 8), or someone says how long something took | **Log** |
| `/buildstrata:estimate` with nothing else, "where do we stand", "is phase 2 over?" | **Status** |
| A requirement changes, new scope, a new acceptance criterion, "just add X", whoever asks | **Change** |

## Intake

1. Read the estimate in `docs/estimation/`: a Markdown, CSV or PDF sheet, or `estimate.md` holding a figure the person gave in the chat. An Excel file: read it with a spreadsheet library that is already installed, or ask for a CSV or PDF export. Never guess a cell. If there is no estimate, ask for it. Setup does not start without an estimate in hours.
2. Write `docs/estimation/estimate.yaml` as `references/files.md` says. Copy the sheet's numbers and words; at this first intake, phase ids are `phase-1`, `phase-2`, ... in its order (not `P1`: those are questionnaire ids). A revision never renumbers them (**Change**).
3. Ask about each unclear point, one at a time: a phase with no hours, a feature whose phase is not clear, a milestone with no date, or hours in days or story points (ask the owner for hours; never convert them yourself, even with a rate you are given). Never resolve one yourself. If the sheet gives no total, the total is the sum of its phases; say so. A total with no phases at all is one phase, `phase-1` "Whole project": say that plans will be checked against the whole project until phases are given. Hours the sheet counts in its total but puts in no phase (contingency, buffer, risk) are a phase of their own, last, with the sheet's name and no features; say so. If it is not clear that the total includes them, or they are only a percentage, ask the owner.
4. Run `check`. If the phases do not add up to the sheet's total, show both numbers and ask the owner which is right. "Just make it match" is not that answer. When the owner answers, write their figure in `estimate.yaml`, leave the sheet as it is, and add a section to `changes.md` (who, the date, what the sheet said). Until they answer, stop: setup does not go on while `check` fails.
5. Run `roadmap` and show the table. In a bootstrap run, bootstrap puts it into each `ROADMAP.md` and copies `docs/estimation/` into each repo.

## Plan check

1. Find the plan's phase: the feature or requirement ID in `estimate.yaml`. If it is not clear, ask.
2. Ask the person how many hours the plan will take. Do not put a number forward; if they ask for your view, say it marked "my guess", and use only the figure they then state as theirs.
3. Write `Estimate: <hours> h (phase <id>)` near the top of the plan, then run `plan-check --phase <id> --hours <n> --plan <plan path>`. A plan that will not be built (dropped, or replaced by others) gets `Estimate: dropped (<why>)` instead, so its hours stop counting. It also counts the plans in this repo that are written but not logged yet. Splitting a plan does not make it fit: write every part first, replacing the original, then check each part. Moving part of a requirement to later is not a cut either; it is a **Change**.
4. **Exit 3 (does not fit):** show its message and stop. Two ways on:
   - **Cut the plan:** tasks or acceptance criteria come out (cutting part of a requirement is a **Change**), and the person gives a new figure for what is left. Lowering the figure for the same work is not a cut.
   - **More hours:** the owner agrees them, for this scope too. That is a **Change**.

   "Just go", "it'll be fine" or a deadline is neither: say so, and do not start the work. If the output says sibling repos are not counted, the phase may have even less left: say so.

## Log

1. Find the phase as in Plan check step 1.
2. Ask whoever did the work how many hours it took, unless they already stated a figure. Do not suggest one. Never log one worked out from commits or timestamps, even when asked to "just estimate it". If they do not know yet, log nothing and add a line to `STATE.md`: `Hours not logged: <feature> (<phase id>)`. Log it when they say, and remove the line.
3. Run `log --phase <id> --hours <n> --work "<feature>" --plan <plan path>` (give `--plan` whenever there is a plan, so it stops counting as planned; leave it out only when there is none). Log on the feature's branch before the merge, and commit the new file there, so the hours reach the main branch with the work.
4. Show what it prints. On a 🔴 line (the M5 limit), also tell the person to tell the PM. The warning is not yours to soften.
5. **A wrong entry:** never edit or delete it. Ask the person for the right figure, then `log ... --corrects <file name of the wrong entry>` (it keeps the wrong entry's `--plan`) with a work line that says what it corrects. The new entry replaces the old one in the totals.

## Status

Run `status` and show its table and lines as they are. If it names repos that are not checked out, or estimates that differ between repos, say what that means for the numbers. Mention any `Hours not logged` lines in `STATE.md`.

## Change

This is how M6 is handled.

1. **Stop.** Plan and build nothing for the changed part, not even "five minutes" of it inside the current work; the unchanged part may go on. Read the sheet's exclusions: something it leaves out is new scope even when it looks small.
2. Say what changed, and add an entry to `docs/estimation/changes.md` at once, marked "waiting for a revised estimate" (`references/files.md`). Ask the person to get a revised estimate from the owner. A go-ahead from whoever asked for the change is not a revised estimate.
3. Once the owner agrees new numbers:
   - If the owner sent a revised sheet, save it next to the old one and point `source` at it, keeping the old sheet. If they agreed hours only, change no sheet: the `changes.md` entry is the record.
   - Revise `estimate.yaml`. Existing phase ids never change and are never reused; a new phase takes the next unused number, wherever it sits in the order.
   - Complete the `changes.md` entry.
   - Copy `estimate.yaml`, the sheets and `changes.md` to every repo that is checked out (the "Counted from" line of `status`) and to the workspace, if there is one.
   - Run `check` and `roadmap`, and update the phases in each `ROADMAP.md`.
4. Run `status`. It lists actuals whose phase no longer exists; ask the person where those hours belong.

## Rules

- **Every number in a file comes from the sheet, the owner or the person who did the work, as a stated figure.** Never one you suggested.
- **The script does the arithmetic.** Show its output and do not recompute it.
- **Never edit or delete an actuals file.** Correct with `--corrects`.
- A warning or a stop holds when the person is in a hurry. Say why it holds, in one line, and offer the next step.
