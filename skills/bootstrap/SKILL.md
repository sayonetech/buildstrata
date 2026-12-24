---
name: bootstrap
description: Use when a developer starts a new project from an empty folder and wants to set up a new project with Buildstrata, run the questionnaire, or bootstrap a project from its PRD and estimate, or when a draft project-profile.yaml exists and the questionnaire should be resumed. Not for adding a feature to an existing codebase or only choosing an architecture (use buildstrata:architect).
---

# Bootstrap

Run the technical questionnaire for a new project and end with an approved `project-profile.yaml`. A script decides which questions are due next; you ask them, read the PRD, and write the answers. Nothing is generated until the tech lead approves the profile.

This version covers questionnaire to approval. Generating the repos and running `buildstrata:install` come in a later version.

## Files this skill uses

| File | Use |
|---|---|
| `../../data/questionnaire.yaml` | Every question id and its exact option text. Copy, never paraphrase |
| `../../defaults/house-defaults.yaml` | `b11`, `b11_fitting`, `no_default`, `unasked`: the only source of defaults |
| `scripts/questionnaire.py` | The engine: `next`, `check`, `summary`. Decides what is due; never writes the profile |
| `references/asking.md` | How to show a screen: AskUserQuestion, marks, more than 4 options, text questions, follow-ups |
| `references/profile.md` | The profile format: sources, pre-fills, follow-ups, the B11 block, approval fields |

Run the engine by its full path from the workspace (the folder bootstrap started in):

```bash
python3 -I <this skill's folder>/scripts/questionnaire.py next --profile project-profile.yaml
```

Below, `next`, `check` and `summary` mean this command with that subcommand. A missing profile counts as empty.

## The loop

1. Run `next`. It prints one JSON object:
   - `{"screen": {...}}`: at most 4 questions, one section, one kind. Show it as `references/asking.md` says.
   - `{"action": "architect"}`: B7 = "Yes, propose it" and the architecture questions are due. Run `buildstrata:architect` in this conversation (Step 5), then run `next` again.
   - `{"done": true}`: nothing is due. Go on to the house defaults (Step 6).
2. Write the answers into `project-profile.yaml` (`references/profile.md`): exact option text and a `source` for each.
3. Repeat. Every answer changes what is due, so always ask the engine; never plan screens ahead.

## Step 1: Start or resume

1. **PyYAML.** Run `next`. If it exits 2 saying PyYAML is needed, show its install line (`pip install pyyaml`, or `uv run --with pyyaml ...`) and stop. Do not go on without the engine.
2. **Approved already.** If the profile has `status: approved`, say so and stop: generation is not part of this version. To change an answer, the tech lead sets `status: draft` and runs bootstrap again.
3. **Empty folder.** The folder may hold only `project-profile.yaml`, `docs/requirements/`, `docs/estimation/`, `docs/architecture*.md`, `docs/adr/` and dotfiles. Anything else: stop and say bootstrap needs an empty project folder (existing projects are not supported in v1). Do not move or delete anything.
4. **Draft.** If the profile exists, run `summary`, say in two lines how far it got, and continue the loop. Otherwise start the loop with an empty profile.

## Step 2: Requirements (section R)

Follow the loop through section R.

- **R1 = "No, write them now (grill-me / to-prd)"**: hand over to `grill-me`, then `to-prd`, when installed; otherwise write a short PRD with the person first. Save it as `docs/requirements/prd.md`, then continue.
- **R2**: files already in `docs/requirements/` or `docs/estimation/` stay where they are. Only documents named from elsewhere are copied, into `docs/requirements/source/`. A link you cannot open: ask the person to export the file into that folder.
- **R6, the estimate gate.** The estimate is required, in hours. When the engine puts R5 and R6 on one screen, ask R6 alone first; then write the pre-fill (Step 3); then ask the R5 follow-ups (Step 4). This is the one place the skill splits an engine screen. Look in `docs/estimation/` and among the R2 documents; save the path and the total hours (and team size when given), for example `docs/estimation/estimate.xlsx: 1,250 hours, team of 5`.
  - **No estimate** (no file and no figure from the person): save the section R answers given so far, ask for the estimate, and **stop**. Say that setup does not start without an estimate in hours and that running bootstrap again resumes here. Never invent an estimate, never write one into `docs/estimation/`, never continue to other sections.

## Step 3: Pre-fill (R3)

If R3 = "Yes, pre-fill and I confirm", read the PRD (and the estimate) and write a pre-fill for each question the PRD settles: `source: prd`, `quote` (the PRD's own sentence; for R7 and R8, the estimate's own line with its file and section), `confirmed: false` (`references/profile.md`). Do not ask anything in this step. Each pre-fill comes back from `next` on its normal screen, shown as the recommended option with its quote. The person's confirmation sets `confirmed: true`; another choice becomes `source: user`.

Unconfirmed pre-fills never open or close a section; only confirmed answers do. Pre-fills the loop never reaches are handled in Step 7.1.

## Step 4: Follow-ups (R5)

When `next` returns R5, do not show its text. List what the PRD raises that no question covers, leaves vague, or contradicts. Ask up to 10 of them, most important first, as clickable questions that each name the PRD section (`references/asking.md`). Save each as `{question, answer, prd_ref}` in `extra_questions`; R5 is answered once that list is non-empty. Any follow-up past the 10th goes to `open_questions`. If the PRD raises nothing, ask the person whether anything is missing and save that one exchange. If the person answers none of them (or says "none" or "skip"), never invent answers: save each prepared follow-up in `extra_questions` with `answer: null` (so the engine moves on) and copy each to `open_questions` with its PRD section.

## Step 5: Facts and architecture (A, B)

Section A comes through the loop. Then:

- **B7 alone.** When a screen holds B7, ask only B7, then run `next` again: B7 decides whether the rest of section B is asked or proposed.
- **B7 = "Yes, propose it"**: `next` returns `{"action": "architect"}`. Run `buildstrata:architect` here, in the main conversation. Tell it first that answers with `confirmed: false` are PRD evidence to weigh, not fixed answers, and that any quoted PRD value it departs from goes into the Consequences of the ADR for that choice. It reads the profile, skips what is answered, asks the rest of A18-A22, B8, B9, B12 and B10, and writes its answers with `source: architect`, `docs/architecture.md` and ADRs (`Proposed`) in `docs/adr/`. On Accept it also asks B11, but in a bootstrap run it does not write the `b11` block (Step 6 does). After B10 = "Accept", bootstrap (not the architect) rewrites every unconfirmed pre-fill whose id the proposal covers: the proposal's value, `source: architect`, the `quote` kept as evidence. Pre-fills the proposal does not cover are left for Step 7.1. Then continue the loop; the engine skips every id now answered.
- **Proposal discarded, or B7 = "No, ask me the questions"**: B11 is still due and comes through the loop. Show "Yes, use the defaults" first, marked (Recommended).

## Step 6: The rest, then the house defaults

Run the loop until `{"done": true}`. Sections come in questionnaire order; the engine never mixes sections on one screen.

With B11 = "Yes, use the defaults", the engine leaves out the house-default questions; you write them now, all at once, as `references/profile.md` says: values from the `b11` block, `source: default`, fitted by `b11_fitting`. Never I5, H8 or any `no_default` id (today I4): those stay due and are asked through the loop. J3 is the list of matching agent names, never the rule sentence. In a bootstrap run only this step writes the block, also after the architect asked B11.

## Step 7: Summary

1. Unconfirmed pre-fills the loop did not ask (`references/profile.md`, Pre-fills):
   - `ask_if` false on the confirmed answers: delete the pre-fill. It can never be asked; this is the only reason to delete one.
   - `ask_if` true but not due (skipped by an accepted architecture or covered by B11): ask the question itself, at most 4 per screen, with its full options from the questionnaire, the PRD value marked recommended and its quote shown. The PRD value picked: `confirmed: true`, `source: prd`. Anything else, Other included: that answer with `source: user`, without `quote` or `confirmed`.
2. Run `summary` and show it as it prints: You / From the PRD / From the architect / House defaults / Defaults, not asked, then anything still due. Add the follow-ups and open questions, and the repos the profile will create (`references/profile.md`, Approval).
3. Ask whether to change anything. A change is asked as that question's screen (exact options) and saved with `source: user`. A changed repo name is kept and written into `repos` at approval. A change to a gate can make new questions due: run the loop again, then Step 7.1 again on the pre-fills the change affects, then show the summary again.
4. Run `check`. It must print nothing and exit 0 before the approval question. Fix every line it prints (usually an option not copied exactly, a missing `other`, or a missing house default) and run it again.

## Step 8: Approval

Ask one question, "Approve this profile and generate the repos?", with exactly these options:

- "Approve and generate (I am the tech lead)"
- "Not yet: save the draft"

**Approve**: ask for the approver's name in plain text, suggesting `git config user.name`. Then write `status: approved`, `approved_by`, `approved_at`, `project: {name, slug}` and `repos`, and change `Status: Proposed` to `Status: Accepted` in the architect's ADRs in the workspace's `docs/adr/` (details in `references/profile.md`). Run `check` once more.

**Not yet**: keep `status: draft` and stop; running bootstrap again comes back to the summary and this question.

Finish with: where the profile is; how many answers came from the person, the PRD, the architect and the house defaults; the open questions; and that generating the repos and `buildstrata:install` are the next steps, not part of this version.

## Rules

- **PyYAML missing**: stop with the install line. Never hand-parse the questionnaire.
- **Never answer for the person.** Every answer is theirs, a pre-fill they confirmed, the architect's after Accept, or a house default after B11 = Yes. No answer: wait; do not pick the recommended option for them.
- **Option text is copied** from the engine or the questionnaire, never paraphrased. Marks like "(Recommended)" are not part of the value.
- **No favoured stack.** Never recommend an option for a `no_default` id; I4 under B11 shows the chosen stack's package manager as a suggestion.
- **Follow-ups: at most 10**; the rest go to `open_questions`.
- **No estimate: stop at R6.**
- **Questions only in the main conversation** (AskUserQuestion does not work in subagents); without buttons, follow the fallback in `references/asking.md`.
- **Write the profile after every screen**, so a stopped run resumes where it was.
- **Answers given early** (a message that already answers a later question): hold them. When the engine reaches that question, show its screen with that answer first, marked "(from your message)". Never write an answer before its screen.
- **An answer that contradicts the PRD**: keep the person's answer, and add a follow-up (or an open question once 10 are used) naming both, with the PRD section. Never drop the PRD evidence silently.
- **"Hurry up" or "just fill it in"**: never fill in answers, pick recommended options for the person, or approve for them. Offer B11 and the PRD pre-fills as the fast path; the person still confirms.
- Generate nothing, create no repos, install nothing.

## Common mistakes

| Mistake | Instead |
|---|---|
| Asking R5 and R6 together because the engine returned them on one screen | R6 alone first, then the pre-fill, then the R5 follow-ups |
| Writing answers from the opening message before their screens | Hold them; show them as "(from your message)" when the engine reaches them |
| Filling in or approving because the person is in a hurry | Ask every due question; only the person approves |
| Quoting nothing, or the PRD, for R7 and R8 pre-fills | Quote the estimate's own line, with its file and section |
| Keeping a pre-answer that contradicts the PRD without a word | Keep it, and add a follow-up or open question naming both |
| A screen with more than 4 questions (the architect's B8, B9 and B12 limits) | Split into screens of at most 4 |
| Stopping at R5 when the person answers no follow-ups | `answer: null` entries in `extra_questions`, copied to `open_questions` |
| Copying the estimate out of `docs/estimation/` | Files already in `docs/requirements/` or `docs/estimation/` stay put |
