---
name: build-feature
description: Use when starting, resuming or finishing any feature, bug fix or change in this repo, when asked to "just build" or "quickly add" something, or when unsure which workflow step comes next.
---

# Build a feature

Every change follows these steps, in this order. Each step is a Superpowers skill: invoke it by name and let it run the step. The project skills named under a step join it. Update `STATE.md` and name the next step when a step ends.

## Track

Full flow for features. Lite track for bug fixes and small changes: one module, under about a day. In doubt, take the full flow.
The lite track shortens steps (the *Lite* notes); it never skips one.

## Steps

1. `requirements-lifecycle`: move the requirement to `in-progress/` (a bug fix: link its issue instead).
2. `superpowers:brainstorming`: the spec, saved in `docs/superpowers/specs/`. A person approves it before planning. *Lite:* a short spec, later the PR description; still approved first.
   - The feature adds or changes an API another repo calls: contract first (Buildstrata workflow step 2c); no code on either side until the contract change is approved.
3. `impact-check`: list the callers, tests and docs the change touches, before the plan.
4. `superpowers:writing-plans`: the plan in `docs/superpowers/plans/`, a verify step for every acceptance criterion. *Lite:* a short plan. The requirement changed? Stop and follow `requirements-lifecycle`.
5. `superpowers:subagent-driven-development` with `superpowers:test-driven-development`: one task at a time, the failing test first, one commit per task. *Lite:* work the short plan directly, still test first.
   - A schema change: `db-migration` before the code that needs it.
   - A choice that changes the architecture, the stack or a rule: `new-adr` before building on it.
6. `superpowers:verification-before-completion`: evidence for each acceptance criterion in `docs/superpowers/verification/`.
   - Browser check (anything a user sees): walk the feature in Chrome as each user role, at desktop and phone widths, and save the evidence.
7. `superpowers:requesting-code-review`: draft PR, review (Claude review + 1 human approval), every finding fixed or answered.
8. `superpowers:finishing-a-development-branch`: merge as the review rule allows, then `requirements-lifecycle` to `completed/`. Releasing? `release-check`.

## Red flags

These mean you are about to skip a step. Stop and take the step.

- "It's a one-line change", "it's obvious", "the user is in a hurry": the track decides how short a step is, not the size of the diff.
- Writing code before an approved spec and plan, or before a failing test.
- Calling it done without verification evidence or with review findings open.
