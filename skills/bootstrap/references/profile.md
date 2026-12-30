# project-profile.yaml: what bootstrap writes

The format is the one `buildstrata:architect` writes (`../../architect/references/output.md`), plus the keys below. Write the file after every screen, before calling `questionnaire.py next` again: the engine reads only the file.

```yaml
status: draft                    # draft | approved
approved_by: null                # set at approval (Step 8)
approved_at: null                # ISO 8601 date and time, UTC
project: {name: "<A1>", slug: "<kebab-case of A1>"}   # set at approval (the preview derives it from A1 in memory)
answers:
  R2: {value: "docs/requirements/source/prd.pdf", source: user}
  R6: {value: "docs/estimation/estimate.xlsx: 1,250 hours, team of 5", source: user}
  A3: {value: "SaaS web app", source: prd, quote: "<the PRD sentence used>", confirmed: true}
  C1: {value: "Yes", source: user}                     # always quote values: YAML reads a bare Yes/No as true/false
  A9: {value: ["India", "EU"], source: user}           # multi-select answers are lists
  D7: {value: "Other", other: "<what the person typed>", source: user}
  B2: {value: "Single repo (monorepo)", source: architect, confirmed: true, asked_with: {C1: "Yes", E1: "No"}}   # asked_with: copied from the engine
  <id>: {value: "<the b11 value for this id>", source: default}
extra_questions:                 # R5: the follow-ups asked, at most 10
  - {question: "...", answer: "...", prd_ref: "4.2 Offline billing"}
open_questions: ["..."]          # follow-ups past the 10th, for the first spec
by_hand: [web]                   # only parts with no tested starter the person makes: backend, web, mobile, infra
repos:                           # derived before the summary (Approval, below), final at approval
  - {name: "<slug>-api", kind: backend, stack: "<D2 option>", path: "<slug>-api"}
```

## Values

- `value` is option text copied exactly from `../../data/questionnaire.yaml`. Anything else is `value: "Other"` with the typed text in `other`. Text questions hold the person's words.
- Multi-select answers are lists, even with one item.
- Never write an answer for a question whose `ask_if` is false, and never one the person did not give, confirm or accept as a default. Exception: a question with `ask_if: never` ("Default, not asked") gets its default when its `applies_if`, if any, holds, whatever B11 says, written with `source: default` at SKILL.md Step 6 (the value is in `unasked` in `defaults/house-defaults.yaml`, the same text as the question's `default`); the end summary shows it and the person may change it there (`source: user`).

## Sources

| source | When |
|---|---|
| `user` | The person chose or typed it, including changing a pre-fill or a default |
| `prd` | A PRD pre-fill: always with `quote` (the sentence used) and `confirmed` |
| `architect` | For B2, F1, F2 and F3 only a proposal until the person picks it on its own screen: then `confirmed: true` is added (ADR 0046). Otherwise: written by `buildstrata:architect`, or by bootstrap for a pre-fill an accepted proposal settled (it keeps its `quote`); bootstrap leaves these alone unless the person changes them |
| `default` | Written from the `b11` block because B11 = "Yes, use the defaults" |
| `implied` | The one option the earlier answers leave, confirmed by the person on its one-option screen (`only_option`, ADR 0014) |

## Pre-fills (R3 = "Yes, pre-fill and I confirm")

1. Claude reads the PRD and, for each question the PRD settles, writes `{value, source: prd, quote, confirmed: false}`. The quote is the PRD's own sentence, copied. For R7 and R8 the quote is the estimate's own line, followed by its file and section, for example `"Phase 1: booking, 320 h" (docs/estimation/estimate.md, Phases)`. A `prd` answer is unconfirmed until it holds `confirmed: true`; `confirmed: false` and no `confirmed` key are the same. Unconfirmed pre-fills do not drive any `ask_if`, so they cannot open or close sections by themselves.
2. The engine returns each unconfirmed pre-fill with `prefill` and `quote` on its question's normal screen; show the pre-fill first, marked "(From the PRD)" with the quote, never "(Recommended)". Confirmed: set `confirmed: true`. Another option chosen: write it as `source: user` and drop `quote` and `confirmed`.
3. When `buildstrata:architect` runs in a bootstrap run, its Step 1 rule for `confirmed: false` answers applies. After B10 = "Accept", bootstrap rewrites each unconfirmed pre-fill whose id the proposal covers as `{value: <the proposal's value>, source: architect, quote: <kept>}`. Not B2, F1, F2 or F3: leave their pre-fill as it is. Each is shown on its own screen, the PRD value marked "(From the PRD)" with its quote; when the person keeps it, it stays `source: prd` with `confirmed: true` (ADR 0046). Pre-fills the proposal does not cover wait for step 4.
4. After the loop and before the summary (SKILL.md Step 7.1), for each pre-fill still unconfirmed:
   - its `ask_if` is false on the confirmed answers: delete it. It can never be asked; this is the only deletion case. A question whose `ask_if` is `never` is not deleted: it takes the next bullet.
   - its `ask_if` is true, or `never` (D16, G7 and the like: the requirements beat its house default, ADR 0040), but the question is not due (skipped by an accepted architecture, or covered by B11): ask the question itself, at most 4 per screen, with the questionnaire's options that fit the earlier answers (`option_if`), exactly as written there, the PRD value first, marked "(From the PRD)" with its quote, only if it fits the earlier answers. A PRD value that does not fit is not offered: show the question without it and add a follow-up (R5) quoting the PRD line, so the conflict is settled with the person. Whatever the person picks is the answer: the PRD value keeps `source: prd` with `confirmed: true`; anything else, Other included, is written with `source: user`, dropping `quote` and `confirmed`. Every id is treated the same way.
   - If a change at the summary alters a gate, run this step again on the affected pre-fills before showing the summary again.

Pre-fill only questions whose `prefill` field in the questionnaire is "Yes" or "Partly" (R7 and R8 included), and never-asked questions (`ask_if: never`) the PRD answers in so many words (ADR 0040). A house default, from B11 or a never-asked default, never replaces a `prd` answer, confirmed or not: it fills only what the PRD leaves open. R8 is the team's roles and how many of each, never people's names or the hours they work (ADR 0022): from the estimate, the person confirms it with "ok". The estimate's `team:` field is optional; when it gives no team, ask R8 plainly ("Which roles are on the team, and how many of each?"). Never a question marked "No (always ask)" (A18, B7-B12, H8, I4, I5 and others).

## Follow-ups (R5)

R5 counts as answered once `extra_questions` is a non-empty list. Each entry holds `question`, `answer` (option text as shown, or what was typed) and `prd_ref` (the PRD section; an item id from the requirements is written `requirements <id>`, never bare, ADR 0044). At most 10 entries; every further follow-up goes to `open_questions` as one line naming its PRD section.

If the person answers none of the follow-ups (or says "none" / "skip"), write each prepared follow-up as `{question, answer: null, prd_ref}` (a non-empty list, so the engine moves on) and copy each to `open_questions` with its PRD section. Never invent an answer.

A person's answer that contradicts the PRD stays as given; add a follow-up (or an open question once 10 are used) naming both, with the PRD section.

An answer the estimate cannot hold (two native apps in a 45-hour estimate) stays as given too; add an open question naming the answer and the estimate's phase or total. Never put your own hours figure in it: the estimate changes only as the estimate skill says (Change).

## House defaults (B11 = "Yes, use the defaults")

Write once `next` returns `{"done": true}`, because the fitting rules need answers from later sections. In a bootstrap run only bootstrap writes this block; the architect asks B11, saves that answer with `source: user`, and does not write the block (its Step 8).

For every key in the `b11` block of `../../defaults/house-defaults.yaml` whose question's `ask_if` is true on the confirmed answers:

- skip I5, H8 and every `no_default` id (the only one the questionnaire marks as a B11 question is I4; none has a value in the `b11` block): they are asked, never defaulted;
- skip ids already answered by the person, the PRD or the architect, and ids holding an unconfirmed pre-fill (step 4 of Pre-fills settles those);
- write `{value: <default>, source: default}` under `answers` (never a top-level `b11:` key), fitted by the `b11_fitting` rules.

Apply each `b11_fitting` line in `../../defaults/house-defaults.yaml` as written. How to write what a line says:

| The line says | Write |
|---|---|
| An id whose `ask_if` is false (for example H4 when H3 = "No") | nothing |
| A value it states (H1b with C6 = SSR, H3 with no UI, H6 unless B4 is REST) | that value, only when its condition holds |
| "Drop" an item of a list (N2) | the list without that item |
| I3's detail "in other" | the default value, with the stack's linter and formatter in `other` |
| I4 | nothing: it is asked (`no_default`), or confirmed on a one-option screen when the languages leave one package manager; the line only gives the suggestion to show |
| A value it derives (I7 team size; J3 agent names) | an option of the question: for I7 the one holding the team size from R6, R8 or the estimate; for J3 the names from `../../agents/catalog.yaml` whose `generated_when` matches, never the rule sentence. An unanswered id in a condition makes it false, as in the engine |

Every value written must be an option of its question: run `questionnaire.py check` after writing.

## Approval (Step 8)

- `status: approved`, `approved_by` (the name the person types; offer `git config user.name` as the suggestion), `approved_at` (now, ISO 8601 UTC).
- `project: {name: <A1 value>, slug: <slug>}`. Slug: A1 lower-cased, accents reduced to plain ASCII letters, every run of other characters turned into one `-`, no `-` at either end ("SlotWise" gives `slotwise`, "Café Orders 2" gives `cafe-orders-2`). If that leaves nothing (A1 has no Latin letters or digits), ask the person for the slug.
- `repos`, from B2 and the gates: "Single repo (monorepo)" gives one repo `<slug>` with `apps/<kind>` folders; "Multi-repo (FE, BE, mobile, infra)" gives one repo per part present: backend `<slug>-api`, web `<slug>-web` if C1 = "Yes" and the backend does not serve the pages (C2 = "Server-rendered by the backend"; a Shopify app always gets its web repo), mobile `<slug>-mobile` if E1 = "Yes" and E2 is not "PWA only" (with C1 = "No" a PWA does get this repo), infra `<slug>-infra` if F1 is answered and not "Manual (console)" (F2 = "Not yet (local only)" skips F1, so no infra repo: ADR 0039); "Hybrid (apps monorepo + separate infra)" gives one apps repo `<slug>` plus `<slug>-infra`, the infra repo only if F1 is answered and not "Manual (console)". `stack` is the option text that names the part's stack (D2, C2, E2, F1); the single apps repo of a monorepo or hybrid has `kind: apps` and a `stack` of those options joined with " + ", in the order backend, web, mobile. Write `repos` into the draft before the summary (SKILL.md Step 7.2), which shows each repo's absolute path; names and paths the person changes there are kept, also when a changed gate means deriving the list again.
- In the workspace's `docs/adr/` (not `docs/adr/superseded/`), an ADR whose status line says `Proposed` (`Status: Proposed`, `**Status:** Proposed`, or `Proposed` under a `## Status` heading) gets `Accepted` when every answer its Decision records equals the profile's current confirmed answer, whatever its source (`user`, `prd`, `architect`, `default` or `implied`); it stays `Proposed` only when an answer it records no longer matches (architecture style B1, stack D1/D2, database D3, hosting F1-F3, others by the ids they name). Name each ADR that stays `Proposed` in the approval message, with the answer that changed. Nothing else in the ADR changes.

"Not yet: save the draft" changes nothing: `status` stays `draft`.

## Set-aside proposal files (Step 7.5)

When B7 changes to "No, ask me the questions" after an accepted proposal, its files describe a design the profile no longer holds. List them: every `docs/adr/*.md` (the README index too) and `docs/architecture.md` or `docs/architecture-proposal.md`. Ask the set-aside question (`references/asking.md`):

- **Set them aside**: `git mv` (or move, when the workspace is not a repo) each file into `docs/adr/superseded/`, keeping its name. Never delete one. The generator copies only `docs/adr/*.md`, so set-aside files reach no repo, and with none left it writes ADR skeletons from the person's answers.
- **Keep them as they are**: leave them. At approval only the ADRs whose recorded answers still match the profile turn `Accepted` (Approval, above); the generator copies every file in `docs/adr/` into each repo, `Proposed` ones too.
