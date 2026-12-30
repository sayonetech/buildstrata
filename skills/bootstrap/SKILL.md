---
name: bootstrap
description: Use when a developer wants to set up a new project from an empty folder with Buildstrata, run its technical questionnaire from a PRD and estimate, resume a draft project-profile.yaml, generate or update the repos from an approved one, or try Buildstrata on an invented sample project ("demo"). Not for adding a feature to an existing codebase. To only choose an architecture, use buildstrata:architect.
---

# Bootstrap

Run the technical questionnaire for a new project, get the profile approved, then generate the repos. A script decides which questions are due next; you ask them, read the PRD, and write the answers. Nothing is generated until the tech lead approves `project-profile.yaml`.

## Files this skill uses

| File | Use |
|---|---|
| `../../data/questionnaire.yaml` | Every question id and its exact option text. Copy, never paraphrase |
| `../../defaults/house-defaults.yaml` | `b11`, `b11_fitting`, `no_default`, `unasked`: the only source of defaults |
| `scripts/questionnaire.py` | The engine: `next`, `check` (`--ready` adds the approval rules), `summary`. Decides what is due; never writes the profile |
| `references/asking.md` | How to show a screen: marks, more than 4 options, text questions, follow-ups, the skill's own screens, the transcript form |
| `references/profile.md` | The profile format: sources, the pre-fill lifecycle, follow-ups, the B11 block and J3, approval fields, set-aside proposal files |
| `scripts/demo.py`, `../../examples/clinic/` | The demo: a sample project and the command that copies it |
| `scripts/preview.py` | Step 7.4 and re-runs: what approval would create, install and change. Changes nothing |
| `scripts/generate.py`, `stackpack.py`, `tf_lock.py`, `references/generation.md` | Steps 9-11 |
| `references/made-packs.md` | Parts with no tested starter: the question, the pack, its checks, additions |

Run the engine by its full path from the workspace (the folder bootstrap started in):

```bash
python3 -I <this skill's folder>/scripts/questionnaire.py next --profile project-profile.yaml
```

Below, `next`, `check` and `summary` mean this command with that subcommand. A missing profile counts as empty.

## Demo

When the person asks for the demo by name (`/buildstrata:bootstrap demo`, "run the demo", "try it on the sample project"). A request to explain how bootstrap works is not one: explain, and offer the demo.

A workspace whose `project-profile.yaml` starts with `# Buildstrata demo` is a demo on every run. On a resume or a re-run, create no folder (skip demo items 1 and 2): this folder is the workspace; run Step 1 as on any run, 1.3 included, and keep demo items 4 to 6 below. The numbered items below are demo items, not the skill's Steps. Keep that comment at the top whenever you write the profile.

1. Run `scripts/demo.py create` (full path, `python3 -I`) from the folder Claude Code was started in. It copies the invented clinic project into a new folder (`buildstrata-demo`, or `-2`, `-3` when one exists) and prints its path. In a demo, the workspace is that folder, not the start folder: begin every command with `cd '<folder>' &&`, and read and write only paths under it. Never read or change a `project-profile.yaml` in the start folder; Step 1.4 does not apply to it.
2. Say in two lines: this is a demo on an invented project (SlotWise, a clinic booking app); a few questions are asked for real and the rest come from prepared answers; nothing is installed and nothing goes to GitHub.
3. Do Step 1.1, 1.2 and 1.5 (a new demo is a draft), then run the loop. The estimate is already in place (`docs/estimation/estimate.yaml`), so Step 2's gate passes without the Intake. Skip Step 3: the pre-fills are already written; add none. The engine asks what the demo left open (A3 is a PRD pre-fill, shown with its quote; then B2, C2 and the web questions that follow C2) and may ask more after a choice; ask them as on any run. The prepared answers are the demo's: say once that they were prepared, and never add to them or change them yourself.
4. Steps 6 to 8 as on any run. Before the summary, say that under "You:" only the questions asked in this demo, and what the person changed, are theirs; the rest were prepared. Before the preview, say its generators and machine parts are what a real run would do; the demo does neither, even if asked. At approval, count as the person's only the answers they gave. The person approves or not, as always.
5. Step 9: generate, fill the prose slots, make the first commit (local). Do not offer or run the project generators (Step 9's "Start the apps"). Skip Step 10 (install) and the GitHub offer.
6. This message replaces Step 11: the repos made and what to look at first (each repo's `CLAUDE.md`, `.claude/`, `docs/adr/`, the README's "Start the app"); that the README's `./setup` (Windows: `.\setup.cmd`) and `make setup` install tools on this machine and is not part of the demo; and that a real project starts in an empty folder with `/buildstrata:bootstrap`.

## The loop

1. Run `next`. It prints one JSON object:
   - `{"screen": {...}}`: at most 4 questions, one section, one kind. Show it as `references/asking.md` says. A screen with `only_option` holds one question the earlier answers leave a single option (`option_if` in `data/questionnaire.yaml`); it comes only when that question is reached. Ask it as a one-option confirmation (`references/asking.md`) and save that option with `source: implied`, or what the person types under Other with `source: user`.
   - `{"action": "architect"}`: run `buildstrata:architect` (Step 5), then `next` again.
   - `{"done": true}`: go to Step 6.
2. Write the answers into `project-profile.yaml` (`references/profile.md`): exact option text and a `source` for each.
3. Repeat. Every answer changes what is due, so always ask the engine; never plan screens ahead.

## Step 1: Start or resume

1. **PyYAML.** Run `next`. If it exits 2 saying PyYAML is needed, show its install line and stop.
2. **Unquoted values.** If `next` exits 1, its error output names each answer that is not text (an unquoted `Yes` or `No` reads as true/false, in a list too). Quote each one in the profile, for example `value: "Yes"`, and run `next` again.
3. **Approved already.** If the profile has `status: approved`, run `check`. If it prints problems, show them and stop. For an answer that no longer fits: the tech lead sets `status: draft`, runs bootstrap again, the engine asks it, then approves. If it prints nothing and no repo in `repos` holds `.buildstrata/manifest.json`, go to Step 9 (a first run, or one that stopped part-way). If one does, this is a re-run: show the preview (Step 7.4). If the preview exits 1, show its problems and stop: the profile is approved, so do not change answers to get past them, and do not move or delete a file it names; the person fixes them. If every repo says "nothing would change" (a repo with no manifest never says it, so a mix of repos with and without one is asked), go to Step 9 without asking: it still offers pending generators and makes a missing first commit. Otherwise ask the re-run question in `references/asking.md` (The skill's own screens), saying that "Update the repos as shown" also offers the generators not run yet and makes a missing first commit. "Update the repos as shown": go to Step 9. "Not now": stop; nothing is written, and Steps 10 and 11 do not run. To change an answer, the tech lead sets `status: draft` and runs bootstrap again.
4. **Empty folder.** The folder may hold only `project-profile.yaml`, `docs/requirements/`, `docs/estimation/`, `docs/architecture*.md`, `docs/adr/`, `stack-packs/`, dotfiles, and the repo folders named in the profile's `repos`. Anything else: stop and say bootstrap needs an empty project folder. Do not move or delete anything.
5. **Draft.** If the profile exists, run `summary`, say in two lines how far it got, and continue the loop.

## Step 2: Requirements (section R)

Follow the loop through section R.

- **R1 = its fourth option** ("No, write them now (grill-me / to-prd)" in `data/questionnaire.yaml`): hand over to `grill-me` when installed; otherwise write a short PRD with the person. Save it as `docs/requirements/prd.md`, then continue.
- **R2**: files already in `docs/requirements/` or `docs/estimation/` stay put; documents named from elsewhere are copied into `docs/requirements/source/`. A link you cannot open: ask the person to export the file into that folder.
- **R6, the estimate gate.** Required, in hours, and answered before any pre-fill or follow-up (the engine holds R5 until R6 is answered). Save the path and total hours (and team size when given).
  - **No estimate** (no file, no figure from the person): save the section R answers so far, ask for the estimate, and **stop**: setup does not start without an estimate in hours; running bootstrap again resumes here. Never invent one, never write into `docs/estimation/`, never go on to other sections.
  - **Estimate given**: a figure given in the chat with no sheet goes into `docs/estimation/estimate.md` first, in the person's words. Then run `buildstrata:estimate` (its Intake), and say it is a bootstrap run. It reads the sheet, asks about what is unclear and writes `estimate.yaml`.
  - **Before Step 3, every run, a resumed one too:** the estimate skill's `scripts/estimate.py check --dir <workspace>` must exit 0. If it does not, run the Intake. If the Intake cannot finish (the owner has not answered yet), save the answers so far and **stop**; running bootstrap again resumes here.

## Step 3: Pre-fill (R3)

If R3 = "Yes, pre-fill and I confirm", read the PRD and the estimate and write a pre-fill for each question they settle, as `references/profile.md` (Pre-fills) says. Ask nothing in this step: they come back on their normal screens.

## Step 4: Follow-ups (R5)

When `next` returns R5, do not show its text. Ask up to 10 follow-ups on what the PRD raises that no question covers, leaves vague or contradicts, most important first, each naming its PRD section (`references/asking.md`). Save them in `extra_questions`; the rest, and the "none" / "skip" case, are in `references/profile.md` (Follow-ups).

## Step 5: Facts and architecture (A, B)

Section A comes through the loop. Then:

- **B7 alone.** When a screen holds B7, ask only B7, then run `next` again.
- **B7 = "Yes, propose it"**: on `{"action": "architect"}`, run `buildstrata:architect` here, in the main conversation, and tell it "this is a bootstrap run". It follows its own rules for unconfirmed pre-fills and for B11 in a bootstrap run, writes its answers with `source: architect`, `docs/architecture.md` and ADRs (`Proposed`). The facts it asks, B8, B9 and B12, are the person's answers: save them with `source: user`. After B10 = "Accept", rewrite the pre-fills the proposal covers (`references/profile.md`, Pre-fills). Then continue the loop. The proposal never settles B2, F1, F2 or F3: each is asked (`references/asking.md`, Repo layout and hosting).
- **Discarded, or B7 = "No, ask me the questions"**: B11 comes through the loop; show it with the engine's `recommended` option first.

## Step 6: House defaults

At `{"done": true}` with B11 = "Yes, use the defaults", write the `b11` block now, all at once, as `references/profile.md` (House defaults) says. Only bootstrap writes it in a bootstrap run. Never I5, H8 or a `no_default` id: those are asked through the loop.

Whatever B11 says, write every question whose `ask_if` is `never` ("Default, not asked") that has no answer yet (a PRD pre-fill counts as an answer: the requirements beat a house default, ADR 0040) and whose `applies_if`, if it has one, holds (P12 only for a Shopify app): its default with `source: default` (`references/profile.md`, Values). The summary shows them and the person may change them there.

## Step 7: Summary

1. Settle the pre-fills still unconfirmed (`references/profile.md`, Pre-fills, step 4).
2. Write `repos` into the profile, derived as `references/profile.md` (Approval) says. Run `summary` and show it as it prints, plus the follow-ups and open questions. Its repos list gives each repo's absolute path, so the person sees where the files will land.
3. Run `check --ready`. It must print nothing and exit 0 before the preview and before the approval question. Fix every line it prints (settle a pre-fill, ask what is still due) and run it again.
4. **Preview.** Run `scripts/preview.py --profile project-profile.yaml --out .` (full path, `python3 -I`, like the engine) with a 10-minute Bash timeout, and show what it prints as it is: the files per repo (on a re-run, those it would add, change or keep, and the stale ones); the project generators that would be offered; what the installer would add; and the project-only items each repo gets after generation (`make setup` installs them into that repo only). **"Parts with no tested starter"**: settle each as `references/made-packs.md` says, then run it again. It writes no file; checking MCP servers starts the ones configured here. It derives `project` from A1 the way approval will; never write `project`, `status` or the approval fields to make it run. Show every file only when the person asks (`--full`). A part it could not preview says why; show that line and go on. If it exits 1, show its problems: an answer it names is settled as in 3; a file or folder in the way is the person's to move, never yours. Any other failure: stop and show it; never ask for approval without a preview.
   Then hold its "Fixed by the stack packs" lines, and every PRD value step 1 could not offer, against the PRD. List each that differs under the heading "Not as written in the requirements": the requirement (its PRD line and section) and what will be generated instead. Show the list, or "None", before the change question; the person sees it before approving (ADR 0040). Add each to `open_questions` with its PRD section unless the person changes an answer to remove it.
5. Ask whether to change anything, with the change question in `references/asking.md` (The skill's own screens). A change is asked as that question's screen and saved with `source: user`. A repo name or path change is written into `repos`. A changed gate, or a changed answer that other options depend on (`option_if`, such as D1, C2 or E2): delete every answer whose `ask_if` is now false (E7 after E2 becomes Native or PWA only), run the loop again, then step 1 on the affected pre-fills, derive `repos` again keeping the person's names, then go back to 2. A change to B7 or B10: delete the B10 answer and run the loop; with B7 = "Yes, propose it" the engine hands back to the architect (Step 5), which shows its current proposal. With B7 = "No, ask me the questions", answers with `source: architect` stop counting (the engine leaves them out) and come back as normal questions; replace each with the person's answer. The proposal's files stay in the workspace: list each `docs/adr/*.md` and `docs/architecture.md` (or `docs/architecture-proposal.md`) and ask whether to set them aside (`references/asking.md`). Set aside moves them into `docs/adr/superseded/`, which the generator never copies; never delete them (`references/profile.md`, Set-aside proposal files).
   After any change, of an answer, a repo name or a path, go back to 2: the summary, the check and the preview run again before this question is asked again.

## Step 8: Approval

Ask the approval question with the exact text and options `references/asking.md` (The skill's own screens) gives for Step 8. Mark neither option.

**Approve**: ask the approver-name question (`references/asking.md`). Write `status`, `approved_by`, `approved_at` and `project`, keep `repos` as shown, and turn each of the architect's ADRs from `Proposed` to `Accepted` when every answer its Decision records equals the profile's current confirmed answer, whatever its source (`user`, `prd`, `architect`, `default` or `implied`); it stays `Proposed` only when an answer it records no longer matches (`references/profile.md`, Approval). Run `check` once more: with `status: approved` it applies the `--ready` rules too. Say how many answers came from each source, then go to Step 9.

**Not yet**: keep `status: draft` and stop; running bootstrap again comes back to the summary.

## Step 9: Generate

Follow `references/generation.md` (Step 9): run `generate.py`, fill only the prose slots it reports, offer to install the missing programs before the generators (after a yes to `Install the missing programs now?`), start the apps from their stack packs (its "Start the apps": show the commands, ask before running any), check the apps made for this project, make the Terraform lock files and the first commit `chore: bootstrap from buildstrata` where there is none, and on a re-run say what to do with kept, new and stale files.

## Step 10: Install

Run `buildstrata:install` from the workspace, so it reads the profile. If it cannot start, say why and go on (`references/generation.md`, Step 10).

## Step 11: Finish

One message: the repos, what was left by hand, keep the workspace, the first feature (`superpowers:brainstorming`), and the feature workflow guide, as `references/generation.md` gives them. Then, when F6 is "GitHub", offer to create the repos that have no `origin` remote on GitHub; nothing is created unless the person says yes.

## Rules

- **Never answer for the person.** The one exception is a demo (the Demo section): the answers already in the profile `demo.py` copied, said to be prepared. Never copy answers from `examples/` into any other profile. Every other answer is theirs, a pre-fill they confirmed, the architect's after Accept (B2, F1-F3: picked by them), a house default after B11 = Yes, or the default of a question that is never asked, or the only option the earlier answers leave (`fill`).
- **No answer on a screen** (declined, closed): pause with the message in `references/asking.md` (No answer on a screen). Any reply that means "go on" ("continue", "declined by mistake"): show that screen again. Never start over or move past it.
- **"Hurry up" or "just fill it in"**: never fill in answers, pick options for the person, or approve for them. Offer B11 and the pre-fills as the fast path; the person still confirms.
- **Answers given early** (a message that already answers a later question): hold them; show them first on their screen, marked "(from your message)". Never write an answer before its screen.
- **R7 / R8 pre-fills** quote the estimate's line, with file and section.
- **An answer that contradicts the PRD, or that the estimate cannot hold**: keep it; see `references/profile.md` (Follow-ups).
- **Option text is copied**, never paraphrased. Marks are not part of the value.
- **"(Recommended)" only for design recommendations**, never on a `no_default` id and never on a pre-fill.
- **At most 4 questions per screen**.
- **Write the profile after every screen**, so a stopped run resumes where it was.
- **Questions only in the main conversation**; without buttons, follow the fallback in `references/asking.md`.
- **Nothing before approval**: no repo, no install. After it, nothing remote without the person's yes, no generator without a yes to `Run these generators now?`, asked after the commands are shown (`stackpack.py check` needs the same yes), and no program installed without a yes to `Install the missing programs now?`. The preview is not the yes for anything.
- **Generated text**: edit only the prose slots generate.py reports (and app files as `made-packs.md` says), never invent a slot; write `TODO:` where the sources say nothing.
- **On a re-run**: never delete a stale or `.buildstrata-new` file, and never commit in a repo that already has commits, even when asked during the run; report them with what to do and give the commands, and the person commits.
- **GitHub repos**: created only after "Yes, create private repos and push", never because the person said "set it all up".
