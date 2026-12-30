---
name: spec-template
description: Use when superpowers:brainstorming has written a feature's design doc and it is about to be approved, when a spec is about to go to planning without numbered acceptance criteria, or when asked to add, write, fix or finish a spec's acceptance criteria, roles, states or copy, including "just mark it approved" or "skip the criteria". Not for writing the plan, a requirement file or an ADR.
---

# Spec template

`superpowers:brainstorming` writes the design doc to `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md`. It has
the intent and the approaches but no acceptance criteria. This skill adds the sections of ADR 0049 to **that same
file**, so the plan, the checks and the verification all read one spec. The plan (`superpowers:writing-plans`) needs
a verify step per criterion, and `plan-check`, `chrome-verify` and the `acceptance-criteria-tracer` agent read the
criteria by their `AC-<n>` numbers: a spec without them gives the later steps nothing to check.

Brainstorming's own sections (intent, goals, approaches, design, what is left to the builder) are what the person
discussed: add to the spec, and leave their text as it is. Where a new answer changes the design, say so in the new
sections and tell the person. The ADR 0049 sections are yours to fix: renumber and rewrite criteria freely until the
spec is approved; after that, follow the numbering rule in `references/sections.md`.

## Steps

1. **Find the spec and the requirement.** The spec is the newest file in `docs/superpowers/specs/` for this feature;
   ask if two fit. No spec yet (a small change brainstorming did not write up, or no Superpowers): create
   `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md` with a short intent, then add the sections. Read the
   requirement where this project keeps them: `docs/requirements/in-progress/`, a row in `docs/REQUIREMENTS.md`, or
   the tracker issue (`CLAUDE.md` says which). Copy its id and text exactly. A requirement with no id gets the next
   free `REQ-<n>`, written beside its text where it is kept (`requirements-lifecycle`). A bug fix with no requirement
   names its issue (`#123` or the link). Found nothing: ask; never invent a requirement.
2. **Set `Touches:`** with the person: `UI`, `API`, `data`, `AI`, or `none`. It decides which sections are needed.
3. **Write the sections** listed in `references/sections.md` (read it now), after brainstorming's sections. Number the
   criteria `AC-1`, `AC-2`, ...; each is one Given/When/Then or one EARS sentence. Cover the requirement's whole text
   and every rule the source documents state for it, including the errors.
4. **Settle the gray areas.** Write each as an `Open:` line where it belongs. If `buildstrata:discuss` is installed,
   hand them to it. Otherwise ask them yourself, one at a time, because people answer the first question in a list
   and skip the rest: with AskUserQuestion where you have it (a design choice puts your recommended option first,
   marked "(Recommended)"; a fact such as `Touches:` gets none), else one plain question and wait. Replace each
   `Open:` line with its answer in place. "Your call" (or "don't ask, you decide") means you decide and mark it
   `(Claude's call)`. Never answer one yourself without asking.
5. **Check it.** Run `python3 -I <this skill's folder>/scripts/spec_check.py <spec>` (`py` in place of `python3` on Windows). It prints JSON and exits 0 when
   the spec is complete. Fix every item in `problems` and run it again until it exits 0.
6. **Hand back for approval.** Show the person the criteria and anything marked `(Claude's call)`, and ask them to
   approve the spec. Approval is theirs: never write "approved" into the spec or a requirement, and do not start
   `superpowers:writing-plans` until they say yes. A spec already marked approved before you added the sections, or
   changed after approval, needs that yes again: the earlier approval did not cover the criteria.

## When someone says to skip it

"Skip the criteria" or "just mark it approved" shortens this step; it does not remove it. Write the sections briefly
(a few criteria, one line per state), run the check, and say in one sentence why: the plan and the checks are built
on the numbered criteria. Then ask for approval. Do not mark it approved for them.

## Common mistakes

| Mistake | Instead |
|---|---|
| Criteria as unnumbered bullets under sub-headings | One list, `AC-1`, `AC-2`, ... in the `Acceptance criteria` section |
| Editing brainstorming's Design or Non-goals | Add sections; note a change of design in them and tell the person |
| Writing the criteria or "Approved" into the requirement file | The spec gets the sections; the requirement file gets only its id, text and status |
| A second file for decisions | Answers replace their `Open:` lines in the spec |
| `Touches:` as prose ("API and data, no UI") | `Touches: API, data` |
| Marking the spec approved because the person is in a hurry | Write the sections briefly, then ask them to approve |
