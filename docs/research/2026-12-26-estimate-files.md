# How does `buildstrata:estimate` store the estimate, the hours spent and the changes?
Date: 2026-12-26   Needs: the estimate sheet's phases, features, hours, milestones and delivery date in a file a script can check (requirement 13, R6, R7); a plan can be checked against the hours left in its phase; hours are logged per phase when a feature is finished, as the person states them; the M5 warning; the M6 change log in `docs/estimation/changes.md`; works when several repos share one estimate, and when two people log hours on parallel branches; plain files in git, no service or account. One researcher's notes; the `union` merge caveat was checked against git's documentation by hand.

## Options

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| **`estimate.yaml` as the baseline, plus one small YAML file per logged entry in `docs/estimation/actuals/`** | Nothing is edited twice, so parallel branches never conflict on any host. Totals are computed, not stored. Same pattern as towncrier news fragments and Changesets | n/a (our format) | n/a |
| `estimate.yaml` plus one shared log file (`hours.yaml` or one line per entry) | One file to read. Two branches that both append conflict; `merge=union` keeps both sides, but git warns the lines land "in random order" and community reports say GitHub's merge button ignores it | n/a | n/a |
| Hours in `estimate.yaml` itself (`used:` per phase) | Smallest; but every log edits the same lines, so parallel branches conflict, and there is no record of what the hours were for | n/a | n/a |
| An existing time format (hledger timeclock or timedot, Org CLOCK, Timewarrior) | Readable, but each needs a parser, and none has self-contained lines that merge safely (timedot lines belong to a date header; timeclock needs in/out pairs; Timewarrior rewrites its files) | GPL / various | Yes |
| Actuals from the tracker (I5) | Jira and GitLab have time logs; Linear has points only; GitHub Projects only custom number fields. Ties a core rule to one tracker and an account | n/a | n/a |

## Findings

Checked by hand (2026-12-26):

- [gitattributes](https://git-scm.com/docs/gitattributes), `union` (seen 2026-12-26): "take lines from both versions, instead of leaving conflict markers. This tends to leave the added lines in the resulting file in random order and the user should verify the result. Do not use this if you do not understand the implications."
- In the repo: generated repos already get `docs/estimation/` (empty), the M6 rule in `requirements-lifecycle`, a `ROADMAP.md` prose slot for the phases, and a copy of `project-profile.yaml` whose `repos` list gives every repo's path, so a script can find the sibling repos of one project.

From the research notes:

### 1. Prior art in AI coding workflows

#### obra/superpowers
- No estimate or time field found in `skills/writing-plans/SKILL.md`; plans are `docs/superpowers/plans/YYYY-MM-DD-<feature-name>.md`, tasks use `- [ ]`. https://github.com/obra/superpowers/blob/main/skills/writing-plans/SKILL.md (seen 2026-12-26)
- Only time-related file seen is a retrospective token/wall-clock analysis: `skills/diagnosing-superpowers/prompts/cost-and-time.md`. https://github.com/obra/superpowers/blob/main/skills/diagnosing-superpowers/prompts/cost-and-time.md (seen 2026-12-26)

#### GSD (gsd-build/get-shit-done -> open-gsd/gsd-core)
- The old repo is archived; its README redirects to open-gsd/gsd-core. https://github.com/gsd-build/get-shit-done (seen 2026-12-26)
- `STATE.md` has `## Performance Metrics`, **Velocity:** "Total plans completed", "Average duration: [X] min", "Total execution time: [X.X] hours", a `| Phase | Plans | Total | Avg/Plan |` table and "Recent Trend". https://github.com/open-gsd/gsd-core/blob/HEAD/gsd-core/templates/state.md (seen 2026-12-26)
- `SUMMARY.md` frontmatter: `duration: Xmin`, `completed: YYYY-MM-DD`, `actuals:`. https://github.com/open-gsd/gsd-core/blob/HEAD/gsd-core/templates/summary.md (seen 2026-12-26)
- Duration is measured, not stated: `PLAN_START_TIME`/`PLAN_END_EPOCH` shell timestamps, then `state.record-metric`. It is AI execution wall-clock, not developer hours. https://github.com/open-gsd/gsd-core/blob/HEAD/gsd-core/workflows/execute-plan.md (seen 2026-12-26)
- `ROADMAP.md` template: "No time estimates (this isn't enterprise PM)". https://github.com/open-gsd/gsd-core/blob/HEAD/gsd-core/templates/roadmap.md (seen 2026-12-26)
- ADR 2629 (Accepted): PLAN.md frontmatter `estimate: {tokens, tasks, confidence}` (+ `raw_tokens`), SUMMARY.md `actuals: {tokens, basis, tasks, commits}`; calibration in `.planning/estimation-calibration.json` with `schema_version`; factor = median(actual/raw), clamp 0.5-3.0, only when n>=3; over-budget flag is "advisory, never a block". Unit is tokens, not hours. Useful design precedent: optional frontmatter, same scale for estimate and actual. https://github.com/open-gsd/gsd-core/blob/HEAD/docs/adr/2629-phase-effort-estimation-calibration.md (seen 2026-12-26)

#### github/spec-kit
- Core `tasks-template.md` format is `[ID] [P?] [Story] Description`; no effort field found. https://github.com/github/spec-kit/blob/main/templates/tasks-template.md (seen 2026-12-26)
- Community extensions (not core, small):
  - `spec-kit-scope` (7 stars, last push 2026-04-11): read-only commands `/speckit.scope.estimate|compare|creep|budget`; three-point Optimistic/Realistic/Pessimistic hours; "hours per phase, requirement, and buffer". https://github.com/Quratulain-bilal/spec-kit-scope- (seen 2026-12-26)
  - `spec-kit-sizing` (1 star, 2026-11-20): XS-XL in `specs/<feature>/size-review.md`, approval in `.size-approval.json` with SHA-256, gate before implement. https://github.com/mauriziopinotti/spec-kit-sizing (seen 2026-12-26)
  - Catalog: https://github.com/github/spec-kit/blob/main/extensions/catalog.community.json (seen 2026-12-26)

#### BMAD-METHOD
- v6.12.4 `sprint-status.yaml`: `generated`, `last_updated`, `project`, `project_key`, `tracking_system`, `story_location`, `development_status:` (map `1-1-user-authentication: done`), `action_items: [{epic, action, owner, status}]`. Statuses backlog / ready-for-dev / in-progress / review / done. No time or points fields. https://github.com/bmad-code-org/BMAD-METHOD/blob/v6.12.4/src/bmm-skills/plan/bmad-sprint-planning/sprint-status-template.yaml (seen 2026-12-26)
- v7 (7.0.0 on 2026-11-29) replaced it with `tickets/tickets.toml` + per-story plan files. https://github.com/bmad-code-org/BMAD-METHOD/blob/main/skills/method/bmod-method/help/v6-to-v7.md (seen 2026-12-26)
- v7 entry fields: `id, type, title, description, verify, covers, okrs, after, hitl, risk, refine`, and `# estimate = 2 # only if the user gives one`. https://github.com/bmad-code-org/BMAD-METHOD/blob/main/skills/method/bmad-agent-po/assets/tickets-template.toml (seen 2026-12-26)
- Jira mapping: "estimate is the Story Points field on a story and a label est:<value> on an epic". https://github.com/bmad-code-org/BMAD-METHOD/blob/main/skills/method/bmad-agent-po/config/jira-ticketing.toml (seen 2026-12-26)
- No actual-time field found in the templates read.

#### Fission-AI/OpenSpec
- `tasks.md` template is numbered checkboxes only (`- [ ] 1.1 ...`); no effort field. Code search for "story points", "estimate hours", "velocity" returned nothing. https://github.com/Fission-AI/OpenSpec/blob/main/schemas/spec-driven/templates/tasks.md (seen 2026-12-26)

#### Kiro
- Files: `requirements.md` (or `bugfix.md`), `design.md`, `tasks.md`; task status "in-progress or completed"; optional sub-tasks marked `*`. The specs page (updated 2026-12-15) mentions no estimate or time field. https://kiro.dev/docs/specs/ (seen 2026-12-26)

**Takeaway (inference):** none of the projects read keeps human-stated actual hours against a contractual phase budget. Hours-based budget checking is new ground; GSD ADR 2629 is the closest design.

### 2. Plain-text time formats

| Format | Append-only? | One line per entry? | Two people in git | People / scripts |
|---|---|---|---|---|
| hledger timeclock | By convention (`echo >>`) | No: `i` + `o` pair | Weak: pairs can interleave | Good / good |
| hledger timedot | By convention | Line per posting, but under a date header | Weak: union can move a line under another date | Very good / good (needs parser) |
| Org CLOCK | No (inside headline's LOGBOOK drawer) | Yes per closed clock | Weak | OK in Emacs / needs Org parser |
| Timewarrior | No: file is re-sorted and rewritten | Yes | Poor (also per-user dir, not repo) | OK / good (JSON to extensions) |
| todo.txt `key:value` | No (lines edited) | Yes | OK for separate tasks | Very good / very good |
| Taskwarrior 3 | No: SQLite | n/a | None (binary) | CLI only |
| git-time-metric | git notes per commit | No | Needs notes merge; default is manual | Poor / custom |

(Merge column is inference from the file structures below.)

- timeclock: `i DATE HH:MM[:SS] ACCOUNT[  DESCRIPTION][;COMMENT]` / `o DATE HH:MM[:SS][ ACCOUNT][;COMMENT]`. "Clock-ins and clock-outs are matched by their account/session name"; unnamed clock-out closes the most recent; time zones are "ignored". https://hledger.org/timeclock.html , source https://github.com/simonmichael/hledger/blob/master/hledger/hledger.m4.md (seen 2026-12-26)
- timedot: date line, then `account  amount` lines; amount = dots (0.25 h each), bare number, or `3h`; comments may carry tags. "convenient for quick, approximate, and retroactive time logging". Closest to "developer states the hours". Same source. (seen 2026-12-26)
- Org: clock-in inserts `CLOCK` + timestamp; clock-out adds `=>HH:MM`; repeated lines go in a `LOGBOOK` drawer. https://orgmode.org/manual/Clocking-commands.html . Estimates live in the `EFFORT` property (e.g. `3:12`, `1d3h5min`). https://orgmode.org/manual/Effort-Estimates.html (seen 2026-12-26)
- Timewarrior: line `inc <ISO start> - <ISO end> # tags # "annotation"`; files `YYYY-MM.data`; `Datafile::commit()` does `std::sort`, `truncate`, rewrite. https://github.com/GothenburgBitFactory/timewarrior/blob/develop/src/Interval.cpp , .../Datafile.cpp , .../Database.cpp . Extension JSON API: https://timewarrior.net/docs/api/ (seen 2026-12-26)
- todo.txt: "A single line in your todo.txt text file represents a single task"; extensions use `key:value` (`due:2010-01-02`). No standard time-spent key in the README. https://github.com/todotxt/todo.txt (seen 2026-12-26)
- Taskwarrior 3 stores tasks in `taskchampion.sqlite3`. https://taskwarrior.org/docs/upgrade-3/ (seen 2026-12-26)
- gtm: time stored as git notes (`refs/notes/gtm-data`), needs separate fetch/push; note header `[ver:1,total:N]`; last push 2022-01-31. https://github.com/git-time-metric/gtm , note/note.go (seen 2026-12-26). Notes merge default is `manual`. https://git-scm.com/docs/git-notes (seen 2026-12-26)

**Easiest for people and scripts (inference):** a one-self-contained-line-per-entry file (date, phase, hours, who, feature) such as CSV/TSV or JSON Lines, or one small YAML file per entry. None of the established formats gives both self-contained lines and safe union merge; timedot is the most readable.

### 3. Merge conflicts

- `merge=union`: "Run 3-way file level merge for text files, but take lines from both versions, instead of leaving conflict markers. This tends to leave the added lines in the resulting file in random order and the user should verify the result. Do not use this if you do not understand the implications." https://git-scm.com/docs/gitattributes (seen 2026-12-26)
  - Usage: `.gitattributes` line `docs/estimation/actuals.log merge=union` (in each repo holding such a file).
  - Inference: unsafe for nested YAML (can give duplicate keys or mixed blocks); only for self-contained lines where order does not matter. An edit to an existing line on both sides keeps both versions silently (double count).
- Hosting caveat (community reports, not official docs): GitHub's PR merge does not honour `merge=union`, so the PR still shows conflicts. https://github.com/orgs/community/discussions/9288 and https://github.com/solids4foam/solids4foam/issues/877 (seen 2026-12-26). Atlassian ticket on a similar Bitbucket problem: https://jira.atlassian.com/browse/BCLOUD-12935 (seen in search results only).
- One file per entry is an established pattern:
  - towncrier: "Rather than reading the Git history, or having one single file which developers all write to and produce merge conflicts, towncrier reads 'news fragments'". Filename = issue/ticket id (or other unique id) + type. https://towncrier.readthedocs.io/en/stable/ , https://github.com/twisted/towncrier/blob/trunk/docs/tutorial.rst (seen 2026-12-26)
  - Changesets: `.changeset/UNIQUE_ID.md` with YAML frontmatter + markdown. https://github.com/changesets/changesets/blob/main/docs/guide/why.md (seen 2026-12-26). The page read does not itself cite merge conflicts as the reason.
  - GSD's old repo also uses `.changeset/`. https://github.com/gsd-build/get-shit-done (seen 2026-12-26)
- Inference: one file per actuals entry (`docs/estimation/actuals/<date>-<feature-slug>.yaml`) works on any host with no attribute config; totals are computed, not stored. Keep `estimate.yaml` for the baseline only, so it changes rarely. `changes.md` can likewise be append-only headed entries or one file per change.

### 4. Trackers (could actuals come from there later?)

- **Jira: yes.** `originalEstimate(Seconds)`, `remainingEstimate(Seconds)`, `timeSpent(Seconds)`; worklogs at `/rest/api/3/issue/{issueIdOrKey}/worklog` with `author, started, timeSpentSeconds, comment`; also `/rest/api/3/worklog/updated`. https://developer.atlassian.com/cloud/jira/platform/swagger-v3.v3.json ; UI: https://support.atlassian.com/jira-software-cloud/docs/log-time-on-an-issue/ (seen 2026-12-26)
- **Linear: estimates only.** Points on a per-team scale ("complexity or size"); the public GraphQL schema has `estimate` and `issueEstimationType` and my search found no `timeSpent`/worklog/time-tracking/time-entry field; hours come from third-party integrations. `hours` and `estimate` appear among reserved field names in the docs. https://linear.app/docs/issue-property , https://github.com/linear/linear/blob/master/packages/sdk/src/schema.graphql (seen 2026-12-26)
- **GitHub Projects: only custom fields.** "You can add custom text and number fields to your project", so hours can be a number field; issue fields include a default `Effort` single-select (High/Medium/Low); no native time log found. https://docs.github.com/en/issues/planning-and-tracking-with-projects/understanding-fields/about-text-and-number-fields , https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/managing-issue-fields-in-your-organization (seen 2026-12-26)
- **GitLab: yes.** `/estimate 1mo 2w 3d 4h 5m` (overwrites), `/spend 1h 2021-01-31` (adds), time tracking report, and `@<time>` in commit messages (GA 18.7). https://gitlab.com/gitlab-org/gitlab/-/blob/master/doc/user/project/time_tracking.md (seen 2026-12-26)

## Not verified

- GitHub's handling of `merge=union`: no official GitHub doc found; GitLab's and Bitbucket's current behaviour not checked. Test on the target host before relying on it.
- Linear: absence of native time tracking rests on the schema search and docs index, not an explicit official statement.
- Kiro: only the main specs page was read; a generated `tasks.md` and sub-pages were not checked.
- "No field found" for superpowers, spec-kit core, OpenSpec, BMAD rests on the templates read plus GitHub code search (default branch, may be incomplete).
- Jira REST payloads taken from the OpenAPI schema; no live call. Permissions and whether time tracking is enabled depend on the site.
- GitLab REST/GraphQL export of time logs not checked.
- Org's insertion order of CLOCK lines and timedot/timeclock behaviour after a union merge were not tested.
- Community spec-kit extensions were read from README only, not run.

## Recommendation

**`docs/estimation/estimate.yaml` as the baseline, and one file per logged entry in `docs/estimation/actuals/`; totals are always computed.** The deciding needs are parallel branches and several repos: a file nobody edits twice never conflicts, on any host and without `.gitattributes`. Each repo logs its own work, and the status adds up the actuals of the sibling repos it can find, naming the ones that are not checked out. `changes.md` stays one file, as the questionnaire already says: changes are rare, need a person's review, and read best in order.

The runner-up, a single shared log with `merge=union`, lost because git itself warns against it, and GitHub's merge reportedly ignores the driver. Taking actuals from the tracker lost because it ties the rule to Jira or GitLab; it can come later as a second source.
