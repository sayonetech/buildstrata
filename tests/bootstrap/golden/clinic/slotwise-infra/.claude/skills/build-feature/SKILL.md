---
name: build-feature
description: Use when starting, resuming or finishing any feature, bug fix or change in this repo, when asked to "just build" or "quickly add" something, or when unsure which workflow step comes next.
---

# Build a feature

Every change follows these steps, in this order. Steps named `superpowers:…` are Superpowers skills: invoke them by name and let them run the step. The other names are this project's skills in `.claude/skills/`. Numbers follow the Buildstrata workflow (0 and 1 are setup and session start). Update `STATE.md` and name the next step when a step ends.

## Track

Full flow for features. Lite track for bug fixes and small changes: one module, under about a day. In doubt, take the full flow.
The lite track shortens steps (the *Lite* notes); it never skips one.
A user telling you to skip a step shortens it to the lite note; it does not remove it. Their request is not approval of a spec: show the spec and get a yes.

## Steps

- Before the first step: check that the git hooks are installed (`.git/hooks/pre-commit` exists, or `git config core.hooksPath` names a folder). If not, run `./setup` (Windows: `.\setup.cmd`) first: without the hooks, commits run no format, lint or secret check.
- Start: `requirements-lifecycle` marks the requirement in progress (a bug fix: link its issue instead).
2. `superpowers:brainstorming`: the spec in `docs/superpowers/specs/`, approved by a person before planning. A feature that enters an area the project has not worked in (a law, a vendor, a protocol): `buildstrata:research` writes a dated, sourced note in `docs/superpowers/research/` that the spec links. Before asking for approval, `buildstrata:spec-template` adds the requirement, the numbered acceptance criteria and the other sections of ADR 0049 to that same spec, then `buildstrata:discuss` finds the gray areas and settles them with the person, one at a time; `spec_check.py` passes and no `Open:` point is left first. Without the Buildstrata plugin, add the sections yourself and settle every `Open:` point first: `Touches:` (`UI`, `API`, `data`, `AI` or `none`), `Requirement` (id and text copied exactly), `Acceptance criteria` (`AC-1`, `AC-2`, ... each Given/When/Then or one EARS sentence), `Roles` and `Compliance`, plus `States` and `Copy` for UI and `Eval plan` for AI. When `Touches:` includes UI, `buildstrata:ui-spec` then writes the UI spec next to it (each screen's design source, layout, components, the look of each state, accessibility, the criteria it serves), approved before planning. *Lite:* a short spec, still in `docs/superpowers/specs/` and approved first; the PR description links it.
   - 2c. `buildstrata:api-contract`, when the feature adds or changes an API another repo calls: contract first (`CLAUDE.md`, "API contract"); no code on either side until the contract change is approved. A breaking change follows the versioning rule there (D15).
3. `superpowers:writing-plans`: first run `impact-check` and put its list in the plan; a verify step for every acceptance criterion. Then `buildstrata:plan-check`: every live criterion has a task and a verify step, and the rest of the spec has tasks too; fix the plan until it passes, and build nothing before. Then `buildstrata:estimate`: the plan states its phase and hours (the person's figure), and they fit what is left of the phase, or the estimate's owner agrees more first. Without the Buildstrata plugin, ask the person for the phase and hours, write them in the plan, and compare them with `docs/estimation/` yourself. *Lite:* a short plan. The requirement changed? Stop: `requirements-lifecycle`.
4. `superpowers:using-git-worktrees`, then `superpowers:subagent-driven-development`: one task at a time, one commit per task. *Lite:* work the short plan directly.
   - A schema change (in the repo that holds the backend): `db-migration` before the code that needs it.
   - A choice that changes the architecture, the stack or a rule: `new-adr` before building on it.
5. `superpowers:test-driven-development` for every task: the failing test first. A bug fix: `superpowers:systematic-debugging` finds the cause, and a failing test reproduces it before the fix.
6. `superpowers:verification-before-completion`: evidence for each acceptance criterion in `docs/superpowers/verification/`.
   - `impact-check` again: grep the diff's names, compared with the Impact list.
   - A feature whose `Touches:` includes UI: `buildstrata:chrome-verify` walks each acceptance criterion in the browser, as each role, at the widths C9 sets (Latest 2 versions of Chrome, Edge, Safari, Firefox; phone + desktop), when H5 says browser checks run (Yes, after every testable feature), and writes the note in `docs/superpowers/verification/`; screenshots stay out of git.
   - Browser check (in the repo that holds the web or mobile UI; repos with no UI skip it): walk the feature as each user role, at desktop and phone widths, and save the evidence.
7. `superpowers:requesting-code-review`: draft PR, review (Claude review + 1 human approval), every finding fixed or answered.
   - Then `buildstrata:archive`, on the branch: the passed criteria fold into `docs/system/<area>.md`, each rule citing `<spec path> AC-n`. Without the plugin, do the same by hand: one rule per line, current behaviour only.
8. `superpowers:finishing-a-development-branch`: if `buildstrata:archive` has not run on this branch, run it first. Then, unless `buildstrata:archive` already did, log the hours it took with `buildstrata:estimate` (the person states them) and commit the new actuals file on the branch. Without the plugin, add `docs/estimation/actuals/<YYYY-MM-DD>-<short-name>.yaml` with `date`, `phase`, `hours` (the person's figure) and `work`; never edit an older one. Then merge as the review rule allows and close the requirement with `requirements-lifecycle` if archive has not. Releasing? `release-check`.

## Red flags

These mean you are about to skip a step. Stop and take the step.

- "It's a one-line change", "it's obvious", "the user is in a hurry": the track decides how short a step is, not the size of the diff.
- Writing code before an approved spec and plan, or before a failing test.
- Calling it done without verification evidence or with review findings open.
