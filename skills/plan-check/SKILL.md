---
name: plan-check
description: Use when a feature's plan already exists in docs/superpowers/plans/ and is about to be executed, when asked whether an existing plan covers the spec or its acceptance criteria, or when the spec changed after the plan was written, including "the plan looks fine, just start building", and right after superpowers:writing-plans writes one. Not for writing the spec or its criteria, nor for checking finished code (buildstrata:chrome-verify).
---

# Plan check

A plan can read well and still leave an acceptance criterion with no task, or a criterion with nothing that proves
it works. Nobody notices until verification, when the work is already done. This skill checks, before any code is
written, that every live criterion of the spec (ADR 0049) has a task that builds it and a step that proves it. It runs
after `superpowers:writing-plans` and before `superpowers:subagent-driven-development` or
`superpowers:executing-plans`.

## Steps

1. **Find the plan and its spec.** The plan is the one the person names, else the newest file in
   `docs/superpowers/plans/` for this feature (if two fit, ask with AskUserQuestion, the plans as options; without
   it, a plain question). Its header names the spec in a `**Spec:**` line; no such line: add the spec's path. A
   lite-track change with no spec at all: say there is nothing to check against, and hand on. A spec that exists
   but has no acceptance criteria, or an `Open:` line: stop and hand over to `buildstrata:spec-template` (or
   `buildstrata:discuss` for `Open:` lines); never plan around it.
2. **Run the check:** `python3 -I <this skill's folder>/scripts/plan_check.py <plan>` (on Windows, `py` for
   `python3`). It prints JSON: `uncovered` (criteria no task names), `unknown` (a task names a criterion the spec does
   not have, or one that was dropped), `no_verify` (criteria with no step that proves them), `digest_changed`, and
   `problems`. If it cannot run (no Python, exit 2), say so; never report a pass you did not see.
3. **Changed criteria first.** If it reports that the criteria changed since the digest was written, the
   requirement changed: hand over to `buildstrata:estimate`, task **Change**, update the plan for the new criteria,
   then re-run with `--accept-change`.
4. **Fix the plan, not the check.** Read `references/plan-lines.md` for the two lines the check reads. For each
   problem:
   - **uncovered:** add the criterion to the `**Criteria:**` line of the task that builds it; if none does, add a task.
   - **unknown:** correct the id, or take it out (a dropped criterion needs no task).
   - **no verify step:** add a step with a `Run:` command and, after it, its `Expected:` result showing the
     criterion works (an expected failure alone is the red step, not the proof), in a task that names it.
   - **the spec fails its own check:** hand over to `buildstrata:spec-template`; do not edit the spec here.
   - **a UI spec the plan does not name:** add `**UI spec:** <path>` under the `**Spec:**` line, so whoever builds
     the plan reads the screens too.
   Re-run until it exits 0.
5. **Read the plan against the spec** (and the UI spec, if there is one), because the script only sees a few
   lines. Each screen in the UI spec needs a task that builds it. A plan can pass the script and still:
   - name a criterion on a task that does not build it (an API task for a criterion about a page);
   - run a test that no earlier step writes;
   - leave out what the spec asks for outside its criteria: a screen or its `States`, the exact `Copy`, a role in
     `Roles` (who may see or do what), a `Compliance` rule, the paths and names the spec's design fixes.
   Fix each in the plan. Where the spec asks for something no criterion covers (a privacy rule, say), plan it anyway
   and tell the person it has no criterion; adding one is a spec change for them to approve.
6. **Record the criteria checked:** re-run with `--write-digest`. A later run warns when the spec's criteria change.
7. **Hours.** Hand over to `buildstrata:estimate`, task **Plan check**, when the project has an estimate
   (`docs/estimation/estimate.yaml`). If it changes the plan (tasks cut to fit), run the check again.
8. **Hand on.** Only when the check passes, say so and go to execution. Until then, do not start building, whatever
   the hurry: an uncovered criterion is work nobody planned.

## Common mistakes

| Mistake | Instead |
|---|---|
| Counting a criterion mentioned in a task's text | Only the `**Criteria:**` line counts; add it there |
| A verify step that only builds or lints | `Expected:` must show the criterion's behaviour, usually a test passing |
| Removing a criterion from the plan to pass | Criteria change only in the spec, through the spec's own rules |
| Starting execution with problems left "to fix later" | The check passes first; execution waits |
| Editing the spec to match the plan | The spec is approved; a needed change is a **Change** (`buildstrata:estimate`) |
