# 8. In v1 the project report runs on demand only and sends nothing

Status: Accepted

## Context
The questionnaire asked how often to send a status report to the PM (M2) and where to send it (M3: Slack channel, email, a Jira / Linear dashboard or a Google Sheet). Sending a report on a schedule needs a scheduler, a connector for each destination, a sign-in, and the exact channel or address. Nothing in Buildstrata did any of that yet, and the answers were only written into STATE.md.

Two further problems:
- **The baseline moves.** The estimate changes when requirements change (M6, `docs/estimation/changes.md`). A report sent on a schedule would spread figures against an old baseline, and a requirement change would read as an overrun.
- **Hours may not exist.** A report can only compare against the estimate if someone logs the hours spent. No skill asks for them yet.

The maintainer decided on this on 2026-12-24 ([#7](https://github.com/sayonetech/buildstrata/issues/7)). No tool, default or format is chosen here, so no research note was written. Scheduled sending is a tool choice; it goes through `decide` later ([#9](https://github.com/sayonetech/buildstrata/issues/9)).

## Decision
- **One skill, run when asked.** v1 has a single report skill: `buildstrata:report`, or `status`; the name is settled when it is built. Someone runs it, and it answers in the chat:
  - per phase, the tasks done, the estimate, the hours spent and a status;
  - the blockers;
  - the next step.
- **Read-only.**
  - It reads STATE.md, the plans, the estimate and the tracker, and changes nothing.
  - It never guesses missing hours or repos; it says what is missing.
  - Run from the project's main folder, it combines the repos cloned there.
  - It says which estimate version it compares against.
- **It sends nothing anywhere.** No schedule, connector or sign-in.
- **Questionnaire.**
  - M2 and M3 are removed.
  - M4 (what the report shows) is now always asked.
  - M1 and M5 stay.
- **Roadmap.** The separate `status` skill is folded into `report`. Scheduled sending moves to the next phase.

## Options considered
- **Keep M2 and M3, and build scheduled sending in v1.** Rejected: it needs a scheduler, connectors and sign-ins, and would send figures based on an estimate that may have changed.
- **Keep M2 and M3 as answers and send later.** Rejected: they would be questions with no effect, and the answers would be stale by the time sending exists.
- **Two skills, `status` and `report`.** Rejected: on demand, they do the same job.

## Consequences
- Setup asks two fewer questions.
- Profiles written before this change may still hold M2 and M3. They are listed as retired in `skills/bootstrap/scripts/questionnaire.py` (`RETIRED_IDS`): `check` and generation ignore them, and any other unknown id is still an error.
- Generated `STATE.md` says to run the report when needed, instead of naming a schedule.
- The report depends on logged hours. The `archive` skill is to ask for them when each feature finishes. Until then, the report shows tasks and says "hours not logged".
- Scheduled runs and sending to other apps are tracked in [#9](https://github.com/sayonetech/buildstrata/issues/9). They will need their own setup questions again.
