---
name: research
description: Use when a feature takes the team into an area it has not worked in (a regulation, a vendor or payment provider, e-signatures, a protocol, a new domain), before or while its spec is written and before it is approved; when asked to find out, look into or research what a feature needs; or when asked to answer a spec's open questions about a law, vendor or protocol "from what you know" or without a write-up. Not for choosing a library or tool for the codebase (record that as an ADR), not for looking up a library's API while coding, and not for open questions that are the person's own product choice (buildstrata:discuss).
---

# Research

A spec that rests on what the model remembers about a law, a vendor or a protocol looks as solid as one that rests on
sources, until the claim turns out to be out of date. This skill puts the facts a new area needs into one dated note
with a link for each, so the person approving the spec can see what it rests on and what nobody could confirm. It
runs during `superpowers:brainstorming` or `buildstrata:spec-template`, before the spec is approved.

## Steps

1. **Frame it.** Read the spec (or the idea, if there is no spec yet), its requirement, `project-profile.yaml`
   (countries in A9, compliance in G1 and the rest of section G) and the spec's `Open:` lines. Write the question in
   one line and the **Needs**: what the feature needs to know, for these countries and this product. If the area is
   not new (the project already does it, or an ADR covers it), say so and stop.
2. **Search, never recall.** If a deep-research skill is installed, hand it the question, the needs and the
   constraints (countries, dates) by name; treat what it returns as leads and open each link you keep. Otherwise
   run the searches yourself, several angles at once. Search for the topic, never with project, client or people
   names. Prefer primary sources (the law's text, the regulator, the vendor's own docs). Every fact you keep needs a
   link you opened in this run and the date you saw it; a fact you could not source goes under Not verified, not
   into Findings. Being told to hurry or "use what you know" shortens the note; it does not drop the sources.
   If nothing can be sourced (no web access, every page blocked), write Findings as `None sourced.`, list the
   points under Not verified, and tell the person plainly.
3. **Write the note** at `docs/superpowers/research/YYYY-MM-DD-<topic>.md` in the format of
   `references/note-format.md`. Keep it short: what the spec needs, nothing more.
4. **Check it:** `python3 -I <this skill's folder>/scripts/research_check.py <note> --spec <spec>` (on Windows, `py`
   for `python3`; leave out `--spec` while there is no spec yet, and run it again once there is). Fix the note until
   it passes. If the script cannot run, say so; never report a pass you did not see.
5. **Feed the spec** (or, with no spec yet, give the note to `superpowers:brainstorming` to cite). Add a line
   linking the note to the spec (`Research: <note path>`, under the requirement).
   Where a finding answers an `Open:` line plainly, propose the answer to the person and cite the note; where it
   needs their decision, leave the `Open:` line for `buildstrata:discuss`, with the finding beside it. Anything
   under Not verified that the spec depends on stays an `Open:` line (often "ask the lawyer" or "ask the vendor").
   Never write a legal or vendor claim into the spec that the note does not source. Do not approve the spec.
6. **Hand back** to `buildstrata:spec-template` or `buildstrata:discuss`, with one line on what changed.

## Common mistakes

| Mistake | Instead |
|---|---|
| Answering from memory because the person is in a hurry | A short note with sources; unsourced points go under Not verified |
| A finding with no link, or a link not opened in this run | Open it, or move the point to Not verified |
| Copying a deep-research summary as findings | Its sources are leads: open each one you keep |
| Writing the answer straight into the spec | The note holds the facts; the spec links it and keeps the decision for the person |
| One generic jurisdiction | The countries in A9, each where the rule differs |
| Choosing a library or tool for the codebase | Record it as an ADR, not a feature note |
