---
name: architect
description: Use when a new project with no code yet needs its architecture, language, framework, database or hosting chosen from its requirements, or when the Buildstrata bootstrap reaches the load or architecture questions (A18-A22, B7-B12). Not for placing a feature inside an existing codebase; use the project's architect agent for that.
---

# Architect

Turn requirements and expected load into **one** proposed architecture. The person accepts it, edits a part, asks for another, or discards it. Accept writes answers into `project-profile.yaml`, so the bootstrap does not ask those questions again.

**Bootstrap run**: this skill was invoked by `buildstrata:bootstrap`, which says so when it hands over. Steps 1, 4 and 8 note what differs; everything else is the same.

No language or framework is the default. The stack is chosen by a visible comparison against this project's needs. Decide the main building blocks only; folders, tables and classes belong to feature specs.

## Files this skill uses

| File | Read it at |
|---|---|
| `../../data/questionnaire.yaml` | Every question: copy question text and option text exactly from here |
| `../../defaults/house-defaults.yaml` | Step 5b (starting points), Step 7 (suggestions), Step 8 (B11) |
| `references/stack-pool.md` | Step 5a: the stack pool, B1 rules, frontend and mobile options |
| `references/load-rules.md` | Step 5b: when to leave a starting point |
| `references/answers.md` | Step 5 and 7: which ids the architecture may answer, and edit dependencies |
| `references/output.md` | Step 5c (proposal layout, failure modes, coverage, trust and data) and Step 7 (profile, architecture.md, ADRs) |

## How to ask

- Run in the main conversation: question buttons do not work in subagents.
- Use AskUserQuestion: at most 4 questions per screen, 2-4 options each. "Other" is added automatically; never list it.
- Design choices: recommended option first, marked "(Recommended)". Facts and load: never recommend. A `no_default` id (`../../defaults/house-defaults.yaml`) is never marked "(Recommended)" on a question; it is chosen only by the 5a comparison, shown with its scores.
- More than 4 options: show the likeliest for this project and say the rest are under "Other". For languages and frameworks, show the top of the 5a comparison, not the best known.
- Skip any question already answered in the profile, the PRD or the conversation.
- No AskUserQuestion: print the screen as a numbered list with lettered options and "or type your own", then stop and wait.
- Never answer for the person. Never install anything. If an optional skill named here is missing, use the stated fallback and continue.

## Step 1: Read what is known

Read `project-profile.yaml` first, if present. If it has `status: approved`, stop before reading anything else (below). Then read the PRD (R2, `docs/requirements/`, or a file the person names) and the estimate (R6, `docs/estimation/`).

- **Approved profile** (`status: approved`): stop and write nothing, not even a proposal file; a request such as "propose a better stack" does not change this. Point to the change path in `buildstrata:bootstrap` Step 1.3: set `status: draft`, run bootstrap again, approve again. If the profile cannot be read, stop and say the file can't be read; do not propose.
- Answers with source `user`, and `prd` answers with `confirmed: true`, are fixed; design around them.
- Any other `prd` answer is PRD evidence to weigh, not a fixed answer. When you depart from one, say so in that choice's ADR Consequences. After Accept in a bootstrap run, bootstrap rewrites them; you do not.
- Answers with source `architect` already present: show them as the current proposal and go to Step 6.
- No PRD: ask in plain text for two or three lines on what the product does and for whom.

## Step 2: Ask the missing facts

Facts, not choices. Ask only what is unknown; never guess silently.

| Screen | ids |
|---|---|
| 1 | A3, A4, A5, A12 |
| 2 | A9, F9, G1, G2 |
| 3 | "What do we build?" (this skill's own question, not in the questionnaire; multi: Web frontend; Mobile app; API only), saved as C1 and E1 Yes/No; AI1; R6 |

With an estimate, also get its total hours and team size.

## Step 3: Ask about load

Ask the gate **A18** first.

- *Answer now*: one screen with A19-A22. Put any PRD figure in the question text.
- *Take the numbers from the PRD*: quote the sentence used for each answer; ask only what the PRD does not cover. If that gets no answer, use its skip default (`references/load-rules.md`, Skip defaults), mark it `assumed: true`, and name it in the proposal's risks.
- *Skip and use defaults*: A19-A22 take the skip defaults in `references/load-rules.md`. Mark each `assumed: true`.

## Step 4: Ask whether to propose, and the limits

1. **B7** alone. Skip it when the person invoked this skill directly (that is a yes). On No: save facts and load, hand back to the questionnaire.
2. Then one screen: **B8** (hard limit: technology or cloud the client insists on), **B9** (budget), **B12** (languages the team has shipped with) as three multi-select questions so all nine languages show, in alphabetical order: "C#; Go; Java", "Kotlin; PHP; Python" and "Ruby; Rust; TypeScript" (the split into three questions is deliberate: one question holds at most 4 options), with "Tick none, or type 'no constraint', to have the best one chosen." Save B12 with the questionnaire's exact option text; nothing ticked saves "No constraint, choose the best".

A team wish ("we'd like Kubernetes") is not B8: show it as the runner-up and say what would justify it.

## Step 5: Propose

### 5a. Choose the stack by comparison

Models drift to Python and the most popular tools. Work in this order and name no favourite before the scores are in. Use `references/stack-pool.md`.

1. **Needs first.** 4-6 needs that differ between stacks, each resting on a PRD quote, a fact, a load answer or the estimate ("implied" allowed, marked). Weight 3 (fails without), 2 (important), 1 (helpful). Cover the main work, not only the hardest feature. "Popular", "modern", "fast", "easy to hire" are not needs unless a quote or figure backs them. Under 500 users online with no heavy machine traffic, speed is not a need unless the PRD describes heavy work per request.
2. **Remove what cannot work**: B8; a host platform that dictates the runtime (A12; check its current docs); a PRD requirement a stack cannot meet; a library the PRD truly needs that exists in one language only. Name what was removed and why. Calling an AI model over HTTP needs no particular language. When a one-language library forces it, compare that language's frameworks plus one other backend with a small service in that language, and drop the four-language rule.
3. **Candidates** from `references/stack-pool.md`: 4+ stacks in 4+ languages, at least one full framework (ASP.NET Core, Django, Laravel, Rails, Spring Boot) and one lean one (Axum, Express / Fastify, FastAPI, Go). Add a stack outside the pool when a need points there. When one part is much heavier, also score a mix; it survives only if its total beats the best single stack by more than 10%.
4. **Score one need at a time across all candidates**: 2 built in or official library; 1 established add-on or some work; 0 by hand or needs a second service. Give the fact behind every 2 and every 0. A reason still true with another stack's name in it is not a reason. Multiply by weight, add up.
5. **Team**: if B12 names languages, add "team has shipped with it", weight 2 (2 named, 0 others). No constraint: leave the row out.
6. **Decide**: stacks at 90%+ of the top total are level. One level: it wins. Several: a **close call**; break it by a B12 language, then fewest parts to run plus missing PRD features, then highest total, and write what decided it. Still level: a **toss-up**; propose the second opinion's first pick (or either) and write "toss-up with <stack>: Show another option gives you that one". Never change a need, weight or score after seeing totals, except in step 7.
7. **Check the finalists** against current docs (Context7 or web) for the deciding facts. Correct and re-add if wrong, and say so. Write "not checked against current docs" for the rest.

Then pick **B1** from the rules in `references/stack-pool.md`, and **C2** / **E2** with 2-3 candidates in one line each.

### 5b. Fit the rest to the load

Every other id starts from `starting_points` in `house-defaults.yaml`, or "by 5a". Leave a starting point only for one of these, named in the proposal:

1. a fixed answer or B8,
2. a quoted PRD requirement,
3. a load rule in `references/load-rules.md`,
4. the chosen stack needs or lacks it (a Redis-based job runner sets D5; no built-in login makes D7 "Other" with the library),
5. nothing in the PRD needs the part (D6, D8, D10 None; D13 "Other": served by the app).

When the answers point to microservices, A4 of "100k-1M" or more, or A19 "Over 5,000", use `system-design-skills` (back-of-the-envelope, then the building block). Missing: show the sizing arithmetic yourself.

### 5c. Check before showing

Layouts for each check: `references/output.md`.

- **Coverage**: map each numbered PRD feature, and each NFR with a number (users, retention, downtime, response time), to the part or id that meets it; an unmet one is `not covered: <why>`. A number the PRD needs but does not give goes under Facts I assumed as "needs clarification"; never guess it.
- **Failure modes**: every box in the diagram has a row: one realistic production failure, what the design does about it, what the person sees (an error, or nothing). A failure nobody sees and nothing handles goes first in Risks.
- **Trust and data**: where personal data lives (G2); where the tenant id is enforced when A5 is multi-tenant; that the F2/F3 region matches F9; the secrets path (F7). When AI1 is not None, also: model calls never own sign-in or state; the fallback when the model fails; a monthly spend cap; for RAG, the access check runs before retrieval. Cite ids; never restate option text.
- **Estimate**: count hours for parts the framework lacks (login, staff screens, jobs). Clearly over: say so and ask for a revised estimate (M6). No estimate: "not checked against an estimate".
- **Budget (B9)**: a monthly cost only from prices looked up now, with source and region, for production + staging. Price every paid part in the design (compute, database, cache, queue or stream, load balancer, NAT, storage); list any part not priced, and if the unpriced parts could push the total past B9, say "cost not checked" instead of a total.
- **Second opinion**, every run, from fresh subagents. Do not repeat after an edit.
  - **Stack**, for a close call, B1 = Microservices, or D3/F2 leaving its starting point without a fixed answer, B8 or load rule forcing it: give one the facts, load, limits, B12, needs and the candidates in shuffled order, **without scores or your pick**, and ask for a ranking with reasons. Report a different first pick with its reason; change yours only for a fact you missed.
  - **Challenge**, always: give one the proposal and ask "Find what is over-built, what requirement is missed, and what simpler design would do. Be specific." Every part beyond its starting point (a cache, queue, search, extra service or extra repo) gets the line `simpler alternative rejected because <fact>`; drop the part when no fact holds.
  - No subagent available: list "no second opinion" as a risk.
- **Skeleton** (after the choice, never a reason for it): `official generator` (name the command), `template` (Go, Rust, when the bootstrap ships one) or `by hand` per part. See `../../stack-packs/README.md`.

Show the proposal in the layout from `references/output.md`. Every id whose condition applies (see `references/answers.md`) appears in it, so nothing is accepted unseen.

## Step 6: Decide (B10)

Ask B10 with exactly its four options.

- **Accept**: go to Step 7.
- **Edit a part**: ask which area, then which choice. Apply it and everything that depends on it (dependency table in `references/answers.md`); keep the rest. Show only changed rows (and the diagram if changed). The person's edit is their decision: state its cost once, in one sentence, then ask B10 again.
- **Show another option**: the next-ranked stack from 5a with what follows from it. When B8 or an edit fixes the stack, differ in B1, C2, F2 or F3 instead; this is the only case where a starting point may move without a 5b reason. A different cloud only when nothing else differs soundly. Keep all edits, fixed answers and B8. Number it, say in one line how it differs, ask B10 again. Never offer a design that breaks a PRD requirement; if none is left, say so.
- **Discard**: save nothing from any proposal. If `project-profile.yaml` already exists, add the facts, load and limits the person or PRD gave (A-section facts, F9, G, C1, E1, AI1, R6, A18-A22, B7-B9, B12) and `B10: Discard`. Say the normal questions follow.

## Step 7: Record (after Accept only)

Write the three outputs described in `references/output.md`: `project-profile.yaml` (merge; never overwrite `user` or `prd` answers), `docs/architecture.md` (or `docs/architecture-proposal.md` if this skill did not write the existing one) with its C4 and sequence diagrams, failure modes and coverage, and ADRs in `docs/adr/`, each with a Rule and a Reversibility line, indexed in `docs/adr/README.md`. Everything stays `draft` / `Proposed` until the tech lead approves the profile.

## Step 8: Offer house defaults (B11)

| Run | Do |
|---|---|
| Bootstrap run, proposal discarded | Skip this step: `buildstrata:bootstrap` asks B11 itself |
| Bootstrap run, after Accept | Ask B11 with "Yes, use the defaults" first, marked (Recommended). Save the answer in `answers` with `source: user`. Do not write the `b11` block: bootstrap writes it when its questionnaire is done |
| Standalone | Ask B11 with "Yes, use the defaults" first, marked (Recommended). On Yes, write the `b11` block from `house-defaults.yaml` with source `default`, fitted by its `b11_fitting` rules. Never write I5 or H8 |

Finish with: files written; how many questions the architecture and the house defaults (not in a bootstrap run) answered; what is still assumed; that the tech lead approves the profile. In a bootstrap run, hand back to the questionnaire, which skips every id now in `answers`.

## Common mistakes

| Mistake | Instead |
|---|---|
| Filling ids the person never saw (payments, logging, compliance) | Only ids in `references/answers.md`; the rest are suggestions or still asked |
| Free-text values ("Django 5.1") | Exact option text, or `Other` with `other` |
| Reasons that fit any stack ("mature", "large ecosystem") | A fact about this stack that answers a quoted need |
| Choosing first, scoring after | Needs and weights fixed before the first score |
| Marking a stack down for having no template | Note it on the skeleton line; the choice stands |
| Showing three designs at once | One proposal; the comparison and runner-up column show alternatives |
| Adding a cache, queue or service "to scale later" | Only with `simpler alternative rejected because <fact>`; a hoped-for scale goes under "Would change this" |
| Presenting skipped load as fact | "Assumed, not confirmed" in the proposal and the first ADR |
| Marking the profile or ADRs approved | `draft` and `Proposed`; the tech lead approves |
| Proposing again over an approved profile because the person asked | Write nothing; give the draft, re-run and approve path (Step 1) |
