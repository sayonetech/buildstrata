---
name: ui-spec
description: Use when a feature spec whose Touches line includes UI has its acceptance criteria and is about to be planned, to write its UI spec before superpowers:writing-plans; also when asked to skip the UI spec or leave the screens to the developer, and when asked for a UI spec, screen spec or design hand-off. Not for writing a screen's code (a page or component), not once screens are built (comparing a built page with Figma, spacing or contrast checks are review, ui-design-reviewer), and not for writing the feature spec (buildstrata:spec-template).
---

# UI spec

The feature spec says what must happen (criteria, roles, states, copy). It does not say what the screen looks like,
and a builder who guesses invents a layout nobody approved. This skill writes that down, screen by screen, from the
project's design source, so the plan and the build follow one agreed look. It is step 2b of the workflow: after the
spec's criteria, before `superpowers:writing-plans`, only when the spec's `Touches:` line includes UI.

## Steps

1. **Read** the spec the person names (ask if two fit). `Touches:` without UI: this skill does not apply. No
   acceptance criteria yet: run `buildstrata:spec-template` first. A lite-track change with no spec: say so and hand
   on. Read its `Roles`, `States` and `Copy`, `docs/system/` for screens that exist, and from `project-profile.yaml`
   the design source (C7) and the widths (C9); if they are not there, ask.
2. **Designer path** (C7 is Figma, Claude Design or the HTML prototype; see `data/questionnaire.yaml` for the exact
   options): read the source by name, never from memory. Figma: the Figma server's design-to-code skill on the frame
   links the developer gives (no Figma server: ask for exported frames or screenshots). Claude Design: ask for the
   design's link or export. Prototype: the file in the repo. A screen or state the source does not cover is an
   `Open:` line.
3. **No-designer path** (C7 is the no-designs option): if `design-system/<project>/MASTER.md` does not exist, have
   `ui-ux-pro-max` write it once (not installed: write it yourself from the guidelines and say so); never overwrite
   one that exists. Then have `frontend-design` (or yourself) build a throwaway HTML sample of the screens following
   MASTER.md, at phone width for a mobile-only project; show it, and do not commit it.
4. **Write** `docs/superpowers/specs/YYYY-MM-DD-<topic>-ui-spec.md` (the spec's topic). Read
   `references/ui-spec-format.md` now and follow it: one `## Screen:` per screen with `Source:` and `Criteria:`, and
   Layout (each C9 width), Components (tokens by name, what each role sees), States (the look of every state the spec
   lists) and Accessibility. Cite copy (`spec Copy: late warning`), never write it out again. Never edit the feature
   spec: copy, a state or a rule the screens need and the spec lacks is an `Open:` line here, and the spec change goes
   back through `buildstrata:spec-template` for approval.
5. **Check:** `python3 -I <this skill's folder>/scripts/ui_spec_check.py <ui-spec> --spec <spec>` (on Windows, `py`
   for `python3`). Fix every problem but `Open:` lines. Ask those one at a time (AskUserQuestion; without it, a plain
   question) and write each answer in; a "your call" answer is decided and marked `(Claude's call)`. Never delete an
   `Open:` line unanswered.
6. **Review:** hand the UI spec and its source to the `ui-design-reviewer` agent where the project has it; without
   it, check the file against the reference's "a good one also has" list yourself. Fix what is found.
7. **Approval is theirs.** Leave `Approved:` blank and ask the designer or tech lead. Only when they say yes, write
   who and when, and go to `superpowers:writing-plans`. The plan must name this file in a `**UI spec:** <path>`
   line under its `**Spec:**` line, so the build reads the screens; `buildstrata:plan-check` fails until it does.

## Common mistakes

| Mistake | Instead |
|---|---|
| Describing screens from memory of "how these usually look" | Read the source; cite it in `Source:` |
| Writing the button and message text again | Cite the spec's Copy or States entry |
| Adding the copy the screens need to the approved spec | An `Open:` line here; the spec change is approved first |
| Deleting `Open:` lines to make the check pass | Ask them; only an answer removes one |
| Filling in `Approved:` yourself | Leave it blank until the person says yes |
| Regenerating MASTER.md for each feature | Write it once; later features follow it |
| Committing the HTML sample | It is throwaway; MASTER.md and the UI spec are the record |
| Skipping it because "the developer will figure it out" | That is the guess this skill removes; a short UI spec is fine |
