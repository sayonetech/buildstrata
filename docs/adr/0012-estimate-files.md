# 0012. The estimate files: baseline, actuals and changes

Status: Accepted (decided by the maintainer on 2026-12-26)

Date: 2026-12-26

## Context

`buildstrata:estimate` (group 1, requirement 13) needs the team's estimate in a form a script can check. It checks each plan against the hours left in its phase, logs hours per phase when a feature is finished, warns at M5, and stops for a revised estimate on a requirement change (M6). A project often has several repos (api, web, mobile, infra) that share one estimate, and two people can log hours on parallel branches. Research: [docs/research/2026-12-26-estimate-files.md](../research/2026-12-26-estimate-files.md).

## Decision

Everything lives in `docs/estimation/`. Bootstrap copies the workspace's folder into each repo, the way it copies `docs/requirements/`.

1. **The sheet, as given** (Markdown, Excel, CSV or PDF), is kept unchanged.
2. **`estimate.yaml` is the baseline.** Claude writes it from the sheet at setup and asks about anything unclear. It never invents a number. `scripts/estimate.py check` validates it.

   ```yaml
   version: 1
   source: docs/estimation/clinic-estimate.md   # the sheet it was read from
   unit: hours
   total: 1100                                  # the sheet's own total; must equal the sum of the phases
   delivery: "Week 14, then 2 weeks of fixes"   # as the sheet says it
   team: "4 people: 1 tech lead, 2 developers, 1 tester"
   phases:
     - id: P1                                   # P1, P2, ... in the sheet's order
       name: Foundations
       hours: 160
       features: [Accounts and roles, Clinic and doctor setup, CI, Staging]
       milestone: "Week 3: staging running"
   ```

   It changes only when a revised estimate is agreed (M6). The new file then replaces the old one in every repo.
3. **Actuals: one file per logged entry,** in `docs/estimation/actuals/<YYYY-MM-DD>-<slug>.yaml`. A file is never edited after it is written, so parallel branches never conflict. Totals are always computed, never stored.

   ```yaml
   date: 2026-02-12
   phase: P2
   hours: 100          # as the person stated it
   work: Reschedule and cancel
   plan: docs/superpowers/plans/2026-02-02-reschedule-cancel.md
   by: developer       # optional
   ```

4. **`changes.md`** gets one dated section per change: what changed, who asked, the estimate before and after, and who agreed it. Changes are rare, need a person's review, and read best in order.
5. **Several repos.** Each repo logs its own work. `estimate.py status` adds up the actuals of every sibling repo it finds next to this one, from the `repos` list in `project-profile.yaml`. It names the repos that are not checked out, and warns when the repos' `estimate.yaml` files differ.
6. **The plan's hours come from the person.** Claude may offer a guess, marked as its own, but the figure in the plan is the one the person gives. The plan states its phase and its hours.

## Options considered

- **Baseline plus one file per entry (chosen):** merges on any host with no setup, and keeps a record of what each hour was for.
- **One shared log with `merge=union`:** this is the runner-up. Git warns that the lines land "in random order", and GitHub's merge button reportedly ignores the driver.
- **`used:` hours inside `estimate.yaml`:** every log edits the same lines, and nothing records what the hours were for.
- **An existing time format (timeclock, timedot, Org CLOCK, Timewarrior):** none of them has self-contained lines that merge safely, and each needs its own parser.
- **Actuals from the tracker:** only Jira and GitLab have time logs. This would tie the rule to one tracker and an account. It could come later as a second source.

## Consequences

- The `report` skill (group 3) reads the same three kinds of file.
- `docs/estimation/actuals/` grows by one small file per finished feature. That is a few hundred files over a long project, which is fine for git.
- A revised estimate that drops or renumbers a phase leaves actuals that point at an old phase id. `status` lists them, so a person can decide.
- Hours depend on people stating them. A feature that nobody logs is simply missing from the totals, and `status` cannot know it.
