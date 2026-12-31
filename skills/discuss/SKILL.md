---
name: discuss
description: Use when a spec in docs/superpowers/specs/ already has its numbered acceptance criteria and someone asks what it is still missing, which gaps or edge cases remain, or whether anything is still open before they approve it; when it has Open: lines to settle; or "don't ask me, just decide" the open points. Not for talking through a new idea before any spec exists (superpowers:brainstorming), and not for writing the criteria themselves (buildstrata:spec-template).
---

# Discuss

A spec is only as good as the questions someone thought to ask. The gaps that matter (a payments job that might
refund a late cancellation, a double click on Cancel, a member who leaves) rarely come up on their own, and a builder
who meets one later guesses. This skill finds a spec's gray areas with a fixed list, writes each as an `Open:` line,
and settles them with the person before they approve the spec (ADR 0049, decision 6). Each answer replaces its line,
so the feature keeps one file.

`buildstrata:spec-template` writes the spec's sections and hands its open points here. Design questions before a spec
exists belong to `superpowers:brainstorming`.

## Steps

1. **Read.** The spec (the `*-design.md` the person names, not its `-ui-spec.md`; if two fit, ask which), the requirement and its sources, the
   project's ADRs (`docs/adr/`), `CLAUDE.md`, and `../spec-template/references/sections.md` for the criterion forms
   and numbering. A spec without `Acceptance criteria` is not ready: run `buildstrata:spec-template` first.
2. **Find the gaps.** Walk `references/gray-areas.md` (read it now). Skip an area the spec, requirement, an ADR or
   `CLAUDE.md` already answers, or that does not apply. Otherwise write an `Open:` line in the section its answer
   belongs to, always one after `Requirement` (never in brainstorming's sections). Keep the existing `Open:` lines. Do not invent gaps to look thorough: a complete spec may need no
   questions, and saying so is a good result.
3. **Ask, one at a time,** because people answer the first question in a list and skip the rest. Use AskUserQuestion
   where you have it, otherwise one plain question, and wait. Most important first: money, permissions and data
   before wording. For a design choice, put your recommended answer first, marked "(Recommended)". For a fact only
   the person knows (does the payments job refund today?), give no recommendation.
   - "Your call": decide that point and mark the answer `(Claude's call)`; for a fact, mark it
     `(Claude's call, assumption: confirm)`.
   - "Don't ask me, just decide": stop asking; decide every remaining point the same way.
   - "Not in this feature": write the point, without `Open:`, in a `Later` section at the end of the spec (add it
     if missing).
4. **Write each answer.** A new rule becomes the next criterion (`AC-<next>`) at the end of the `Acceptance criteria`
   list, wherever its `Open:` line sat; remove that line. Other answers replace their line in `States`, `Copy`,
   `Roles`, `Compliance` or `Later`. If an answer changes an existing criterion, rewrite it before approval; after
   approval, follow Numbering in `sections.md` and ask for approval again. Never edit brainstorming's sections
   (intent, goals, approaches, design) beyond replacing an `Open:` or `TBD` line there; if an answer changes the
   design, say so in a new line in the sections after `Requirement` (never in Design or Non-goals) and tell the
   person.
5. **Check and hand back.** Run `python3 -I <this skill's folder>/../spec-template/scripts/spec_check.py <spec>` (on
   Windows, `py` for `python3`) and read its JSON. Repeat until `open` is empty and no problem names a criterion's
   form or a placeholder; leave other problems (a missing section, no `Touches:`) to `buildstrata:spec-template`, and
   name them in your reply. List what you settled, assumptions to confirm first, then the other `(Claude's call)`
   items. If `buildstrata:spec-template` sent you here, go back to its step 5 (the full check); its step 6 asks for
   approval. Otherwise ask the person to approve the spec. Approval is theirs: never write "approved" into the spec,
   and do not start `superpowers:writing-plans` until they say yes.

## Common mistakes

| Mistake | Instead |
|---|---|
| A list of questions in one message | One question, wait, write the answer, then the next |
| Asking what an ADR or the spec already decides | Read them first; skip what is answered |
| A quiz on a spec that is already complete | Say which areas you checked and found answered |
| Answers kept in a separate notes or decisions file | Each answer replaces its `Open:` line in the spec |
| Your choice written as if the person made it | Mark it `(Claude's call)` and list it in the reply |
| Out-of-scope answers turned into criteria | They go to `Later` |
