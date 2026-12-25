# The estimate files (ADR 0012)

All in `docs/estimation/`. Bootstrap copies the workspace's folder into each repo, but not `actuals/`, which each repo fills with its own work.

## The sheet

The team's file, kept unchanged, whatever its format.

## `estimate.yaml`: the baseline

```yaml
version: 1
source: docs/estimation/clinic-estimate.md   # the sheet, relative to the repo root
unit: hours
total: 1100                                  # the agreed total: the sheet's, until a Change revises it; the phases add up to it
delivery: "Week 14, then 2 weeks of fixes"   # optional, the sheet's words
team: "4 people: 1 tech lead, 2 developers, 1 tester"   # optional
phases:
  - id: phase-1                              # phase-1, phase-2, ... in the sheet's order; never renumbered or reused
    name: Foundations
    hours: 160
    features: [Accounts and roles, Clinic and doctor setup, CI, Staging]   # optional; the sheet's names
    milestone: "Week 3: staging running"     # optional
```

- If the sheet lists features or tasks with hours but no phases (R7), each line of the sheet is a phase.
- Use requirement IDs in `features` when the sheet has them, for example `"R-12 Booking"`.
- The file changes only for a revised estimate agreed by its owner (a **Change**), or when the owner says which of two totals is right. Then it changes in every repo and in the workspace.
- A revision keeps every existing phase id, so logged hours stay with their phase. A new phase takes the next unused number (`phase-7` after `phase-6`), even when it sits between two others; a dropped phase's id is not used again.

## `actuals/<YYYY-MM-DD>-<slug>.yaml`: one per logged piece of work

`estimate.py log` writes these. It never overwrites a file; a second entry on the same day gets `-2`.

```yaml
date: 2026-02-12
phase: phase-2
hours: 100          # as the person stated it
work: Reschedule and cancel
plan: docs/superpowers/plans/2026-02-02-reschedule-cancel.md   # optional
by: developer                                                  # optional
corrects: 2026-02-11-reschedule-cancel.yaml                     # optional: the entry this one replaces in the totals
```

The totals are always computed by `estimate.py`, and never stored. To correct an entry, log a new one with `--corrects <the wrong entry's file name>` and a `work` line that says what it corrects: the new entry counts, the wrong one no longer does, and neither file is edited.

## `changes.md`: one section per change, newest last

```markdown
## 2026-02-20: online payments (new requirement)
- Asked by: clinic chain (product owner)
- What changed: online card payments at booking; the estimate said "no online payments"
- Estimate before: 1,100 h
- Revised estimate: 1,220 h; new phase-7 "Payments", 120 h; delivery week 14 -> week 16
- Agreed by: the tech lead, 2026-02-24
```

Add the section as soon as the change is raised, with the heading ending "(waiting for a revised estimate)" and only the first two lines:

```markdown
## 2026-02-20: online payments (new requirement), waiting for a revised estimate
- Asked by: clinic chain (product owner)
- What changed: online card payments at booking; the estimate said "no online payments"
```

Until the owner agrees, the change waits and nothing is built. Then remove "waiting for a revised estimate" from the heading and add the other lines. A total the owner settled at intake gets the same kind of section ("Estimate before" is what the sheet said).
