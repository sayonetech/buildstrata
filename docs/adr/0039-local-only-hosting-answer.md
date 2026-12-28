# 0039: A "Not yet (local only)" hosting answer

- Status: Accepted
- Date: 2026-12-28
- Issue: [#102](https://github.com/sayonetech/buildstrata/issues/102) (item 13), [#94](https://github.com/sayonetech/buildstrata/issues/94), [#108](https://github.com/sayonetech/buildstrata/issues/108)

## Context

F2 ("Cloud") has no answer for a project with no hosting yet. The trials took the closest options, so cloud defaults
leaked in: a CloudWatch log destination (F14), budget alarms (F15), CloudWatch dashboards (L3), a deploy flow (N4) and
cloud backups (K4). The generated `CLAUDE.md` once read "Manual (console) on On-prem, VMs with Docker (EC2 + Caddy)".

## Decision

F2 gains the option "Not yet (local only)". The maintainer chose this direction on 2026-12-28. The list of what it
skips is set here.

- **Not asked, and nothing generated for them:** F1 (infra tool), F3 (compute), F7 (secrets store; local secrets stay
  in the git-ignored env file, from its template), F9 (region), F14 (log destination), F15 (cloud budget), L3
  (dashboards), N4 (deploy flow), N5 (preview environments), N8 (rollback) and K4 (backups).
- **N6** (migrations in the pipeline) is not asked either; migrations run locally, as the pack already documents.
- **No infra repo and no deploy workflow** are generated. CI (N1, N2) still runs every check on each PR.
- **F4** keeps only "dev".
- **The project profile** records F2 = "Not yet (local only)". Re-running the bootstrap with a real cloud later asks
  the skipped questions and adds the infra repo and deploy workflow.

## Consequences

- A local-only project gets no cloud wording, no cloud services in its docs and no deploy steps that cannot run.
- The bootstrap needs `ask_if` / `skip_if` conditions on F2 for the questions above, and tests for this path.
- F2 has seven options. The questionnaire shows more than four as a list, as it does today.
