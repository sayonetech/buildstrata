# Feature workflow, batch 2: research, api-contract, using-buildstrata

Date: 2026-12-31. Refs #173 (skills 7 to 9 of 9). Same branch and PR as batch 1
(`docs/superpowers/specs/2026-12-31-feature-workflow-batch-1-design.md`); one PR for both batches.

## Intent

Finish group 2 of `docs/roadmap.md`. After this batch every step in `docs/workflow.md` has its Buildstrata skill,
and a session in a generated project is told, at start, which of them runs before or after each Superpowers skill.
Rule from #173 decision 7 still holds: Superpowers is used by name, never copied or changed; each skill stays thin
(a template, a check or a hand-off).

## Goals

1. `buildstrata:research`: for a feature that enters an area the team does not know, write a dated research note
   the spec links, before the spec is approved (workflow step 2).
2. `buildstrata:api-contract`: for a feature that adds or changes an API another repo or service calls, write the
   contract change, get it approved, then produce the handoff package (workflow step 2c and its five rules).
3. `buildstrata:using-buildstrata`: the routing skill, injected at session start in Buildstrata projects only.

## Non-goals

- No change to Superpowers or to any skill it ships.
- No new questionnaire question. api-contract reads B4, D15, D16 and H6; research reads A9 (countries) and section G (compliance) to frame
  its question.
- No hosted service or paid account in any tool api-contract uses.
- Group 3 (`next`, the Stop hook) is not part of this batch (#179).

## Decisions taken with the maintainer (2026-12-31)

1. **The SessionStart hook is the plugin's own, guarded.** `hooks/hooks.json` in this plugin runs a script that
   injects `using-buildstrata` only when the working directory (or its git root) holds `project-profile.yaml`;
   elsewhere it prints nothing. Generated projects get no extra hook, and a plugin update reaches old projects
   without regenerating them. The script follows the Superpowers hook's portability notes (no reliance on PATH,
   JSON output per platform) without copying its code.
2. **`research` is thin.** It hands the searching to an installed deep-research skill by name when there is one,
   else runs the searches itself. Buildstrata owns only the note format, a stdlib check on the note, and the link
   from the spec.
3. **api-contract tools** (mock server, client generator, breaking-change check, where a shared contract lives):
   decided through `decide`, research note `docs/research/2026-12-31-api-contract-tools.md` and ADR 0052, before
   the skill is written. Pending.

## The three skills

### research

- **When:** during or before `superpowers:brainstorming`, when the feature touches a domain, regulation, vendor or
  technique the project has not used; also when asked to research a topic for a feature. Not for this repo's own
  tool choices (that is `decide`), and not for library API lookups while coding.
- **Output:** `docs/superpowers/research/YYYY-MM-DD-<topic>.md` with: Question, Date, Needs (from the feature),
  Findings (each with a link and "seen YYYY-MM-DD"), Not verified, What this means for the spec.
- **Check:** `scripts/research_check.py` (stdlib): every finding has a link and a seen date; Not verified exists
  (may say "none"); the feature spec links the note. `spec_check` stays unchanged.
- **Hand-off:** back to brainstorming / spec-template; open points become `Open:` lines for `discuss`.

### api-contract

- **When:** the spec's `Touches:` names an API that another repo, app or service calls (B4 set), or someone asks to
  change an endpoint another repo uses. Lite-track changes inside one repo with no consumer skip it.
- **Steps (workflow step 2c rules 1 to 5):** find the owner repo's contract (`openapi.yaml` for REST, per the
  2026-12-27 API foundation note); write the change; run the breaking-change check against the last approved
  version; a breaking change needs the version bump and notice D15 asks for; get the owner and each consumer to
  approve; then build the handoff package (contract version, mock server command, generated clients, changelog
  entry). No backend, web or mobile code before approval.
- **Check:** `scripts/contract_check.py` (stdlib): changelog entry present for the new version; the spec lists every
  consumer repo; the version is higher than the last tag. The plan order (contract, then server and consumers,
  then an end-to-end check) is a skill step, not a script check. The tool calls
  themselves are pinned commands named in ADR 0052, run by the skill, not reimplemented.
- **Wiring:** build-feature template gets a step-2c line when B4 is set; api-contract-checker agent keeps its job of
  checking consumer calls in CI.

### using-buildstrata

- **What it says:** one table, step by step, mirroring `docs/workflow.md`: which Buildstrata skill runs before or
  after which Superpowers skill, and when each one applies (C1 for chrome-verify, `Touches:` UI for ui-spec, B4 for
  api-contract, new areas for research). It points to the project's build-feature skill for the full flow and
  never repeats Superpowers' own instructions.
- **Size:** short enough to inject every session (target under 4 KB).
- **Hook:** `hooks/hooks.json` + `hooks/session-start` (decision 1), with a test that it prints nothing outside a
  Buildstrata project and valid JSON inside one.

## Testing

Same as batch 1: each script test-first; evals in `tests/<skill>/` with and without the skill; triggering prompts;
`skill-reviewer` on each; full `tests/run.sh`, ruff, `scripts/check.sh`. The hook gets a shell test.

## Left to the builder

File names inside each skill, the exact table wording in using-buildstrata, fixture contents.
