# How `buildstrata:architect` compares with the leading architecture skills
Date: 2026-12-24   Needs: our `architect` skill should be clearly better than the architecture skills people already install. This note lists what each competitor does better, where ours already wins, and the changes, ranked, that would close the gaps. It borrows ideas only, never text.

All sources were accessed on 2026-12-24. Upstream skill files were read through the GitHub API (`gh api repos/<repo>/contents/...`) from the default branch. Star counts come from the GitHub API on that date and count the whole repo, not the one skill.

## Question

What do the five named competitors, and other strong architecture skills, do that ours does not? How do we rank the gaps by impact on the person who runs the skill?

Ours is `skills/architect/SKILL.md` plus `references/answers.md`, `load-rules.md`, `output.md` and `stack-pool.md`, with evals in `tests/architect/`. It runs after requirements and before bootstrap. Its output is one proposal, written as answers in `project-profile.yaml`, `docs/architecture.md` with a Mermaid diagram, and ADRs in `Proposed` status.

## Options

| Skill | What it is | Stars (2026-12-24) | Licence | Maintained (last push) | Source |
|---|---|---|---|---|---|
| mattpocock/skills: `improve-codebase-architecture` and `codebase-design` | Refactoring of **existing** code. It scans git hot spots, writes an HTML report of "deepening" candidates with before/after Mermaid diagrams, then grills the person through one candidate. `codebase-design` gives the vocabulary (module, interface, depth, seam, adapter), the deletion test, and "design it twice" with 3+ parallel subagents under different constraints | 356,710 | MIT | 2026-12-23 | `skills/engineering/improve-codebase-architecture/SKILL.md`, `skills/engineering/codebase-design/{SKILL,DESIGN-IT-TWICE}.md` |
| garrytan/gstack: `plan-eng-review` | Review of an existing plan, diff or path. Steps: scope gate, then a Scope Challenge (what already exists, the minimum change, complexity gate at 8+ files or 2+ new services), then four sections (architecture, code quality, tests, performance). Every finding is a D-numbered decision with a comparison grid saved to a ledger. Required outputs: NOT in scope, What already exists, ASCII diagrams, **failure modes** (a silent failure with no test and no handling is a "critical gap"), parallelization lanes, unresolved decisions. "Design-twice" plus eight red flags when a plan adds a module | 145,627 | MIT (the design-twice part credits pstack, MIT) | 2026-12-24 | `plan-eng-review/SKILL.md.tmpl`, `sections/review-sections.md.tmpl`, `sections/checklist.md.tmpl` |
| bmad-code-org/BMAD-METHOD: `bmad-agent-architect` ("Winston") | A persona that hands off to `bmad-facilitate` with 12 templates. `arch-spine`: paradigm and boundaries with a dependency flowchart, AI/probabilistic boundaries, `AD-n` decisions each with Binds / Prevents / Rule, consistency conventions, a stack with web-verified versions, operations, a core-entity ERD, explicitly deferred decisions. `tech-evaluation`: disqualifiers and weights locked **before** scoring, build/keep-current as a baseline, TCO and lock-in. A six-dimension rubric (strong / adequate / thin / broken) | 57,295 | MIT, plus a trademark notice on "BMad" names | 2026-12-23 | `skills/method/bmad-agent-architect/SKILL.md`, `customize.toml`, `bmod-method/doc-templates/{template-arch-spine,template-tech-evaluation,rubric-architecture}.md`, `docs/plan/design-ux-and-architecture.md` |
| wshobson/agents: `architecture-patterns`, `architecture-decision-records`, C4 agents | `architecture-patterns`: a reference on Clean / Hexagonal / DDD with Python examples. ADR skill: when to write an ADR, its lifecycle (Proposed, Accepted, Deprecated, Superseded), an index README, several templates. C4: a command that documents an **existing** repo bottom-up with four agents (code, component, container, context) and OpenAPI for containers | 44,085 | MIT | 2026-12-24 | `plugins/backend-development/skills/architecture-patterns/SKILL.md`, `plugins/documentation-generation/skills/architecture-decision-records/SKILL.md`, `plugins/c4-architecture/{commands,agents}/*.md` |
| alirezarezvani/claude-skills: `senior-architect` | Three Python scripts that read an existing repo (diagram generator, dependency analyzer, pattern detector), plus decision checklists: database, pattern by team size, monolith vs microservices, and a tech decision guide with comparison tables | 31,603 | MIT | 2026-12-05 | `engineering-team/skills/senior-architect/SKILL.md`, `references/tech_decision_guide.md`, `scripts/project_architect.py` |
| obra/superpowers: `brainstorming` (others to borrow from) | Clarifying questions, then 2-3 approaches with trade-offs and a recommendation, the design shown in sections with approval after each, then a self-review of the spec (placeholders, contradictions, ambiguity, scope) | 343,170 | MIT | 2026-12-24 | local copy `superpowers/5.1.0/skills/brainstorming/SKILL.md` |
| github/spec-kit: `plan` (others to borrow from) | "Technical Context" fields (performance goals, constraints, scale, each "NEEDS CLARIFICATION" when unknown). A Constitution Check gate before and after design. A Complexity Tracking table: each violation with "simpler alternative rejected because" | 156,764 | MIT | 2026-12-22 | `templates/plan-template.md` |
| gsd `discuss-phase` (others to borrow from) | Finds "gray areas", lets the person pick which to discuss, locks decisions, and moves scope creep to deferred ideas | n/a (installed locally) | not checked | n/a | local `~/.claude/skills/gsd-discuss-phase/SKILL.md` |

## Findings

### What each competitor does better than ours

- **gstack plan-eng-review**
  - It forces a **failure-mode pass per diagrammed path**: a realistic production failure, whether a test or error handling covers it, and whether the user sees an error or nothing. A silent, uncovered failure is flagged as a critical gap.
  - Its "minimum change" Scope Challenge is mandatory.
  - "NOT in scope" and "What already exists" are required outputs.
  - Unresolved decisions are listed, never silently defaulted.
  - Weaknesses:
    - It reviews a plan; it does not propose a stack.
    - The procedure is very heavy: a ledger, Read-back verification of every saved question, D-numbering.
    - "Boring tech" is its only stack stance.
- **BMAD architect**
  - Every decision is checked against the PRD's **numeric** targets (latency, throughput, recovery, cost) and its invariants. Every driving requirement must map to the design (rubric dimensions 2 and 5).
  - Each decision carries a **Rule** that later work cites, and a **Prevents** line naming the divergence it stops.
  - It has a **consistency conventions** table (naming, IDs, dates, error envelopes) so separately built parts fit.
  - It has an **explicitly deferred decisions** list, each with an owner and a revisit trigger.
  - The AI section is strong: deterministic code owns auth and state; non-AI fallbacks; ACL isolation before retrieval; eval gates; spend and loop caps.
  - `tech-evaluation` adds TCO and **exit cost / lock-in**.
  - It includes a core-entity ERD (names and relationships only).
  - Weaknesses:
    - It is the costliest method measured; see "Cost" below.
    - It depends heavily on its own scaffolding (`_bmad/`, uv scripts, a ticket tree).
    - Decisions are coached, not scored, in arch-spine.
- **mattpocock**
  - "Design it twice" runs 3+ parallel subagents, each under a different design constraint, then compares them on depth, locality and seam placement.
  - The deletion test and a precise vocabulary help reviews. ADRs exist so later reviews do not reopen settled choices.
  - Weaknesses:
    - It handles existing code only.
    - Its examples are in TypeScript.
    - Its own site reports that one user found the grilling loop "borderline unusable" (tens to hundreds of questions) and that it "went in circles" on an eight-year-old codebase.
- **wshobson**
  - It follows the C4 model and says that context and container diagrams are enough for most teams.
  - Its ADR lifecycle includes **Superseded / Deprecated** and an ADR index README.
  - Weaknesses:
    - Its C4 workflow documents existing code bottom-up, which is costly: one agent call per directory.
    - `architecture-patterns` examples are in Python.
- **alirezarezvani senior-architect**
  - Its scripts give repeatable, checkable outputs for existing repos.
  - Weaknesses:
    - Its decision guidance is generic and leans on popularity, e.g. a frontend table row "Job market: Largest" and "PostgreSQL → Default choice for most applications".
    - The pattern choice uses team size, not requirements.
    - It handles existing code only.
- **spec-kit plan**
  - Unknown performance and scale values must be written as "NEEDS CLARIFICATION", not guessed.
  - Complexity Tracking makes each added part name the simpler alternative and why it was rejected.
- **superpowers brainstorming**
  - It self-reviews the written design for placeholders and contradictions before showing it.

### Ours compared, dimension by dimension

| Dimension | Ours today | Best competitor practice | Verdict |
|---|---|---|---|
| Requirement coverage / NFRs | Needs drive the stack (4-6, each quoted); load questions A18-A22; budget and estimate checks | BMAD: every requirement maps and every decision is checked against numeric targets; spec-kit: NEEDS CLARIFICATION | **Gap**: no check that every PRD feature and NFR maps to a part |
| Trade-off presentation | Scored comparison of 4+ stacks in 4+ languages, weights fixed before scoring, a runner-up column per area | BMAD tech-evaluation locks weights before scoring (same idea); others give prose or tables | **Ours wins** |
| Failure modes and risks | "Risks: 2-4"; a single point of failure is named for the one-VM rule | gstack: one failure per path, silent and uncovered = critical gap | **Gap (largest)** |
| Data flow | One ASCII diagram of about 10 lines, Mermaid in architecture.md | gstack: diagrams of non-trivial flows; BMAD: dependency flowchart plus ERD | **Gap** |
| Diagrams (C4 / Mermaid) | One diagram, no level named | wshobson: C4 context plus container | **Gap** (small, cheap to fix) |
| ADR output | One per style, stack, database, hosting, plus each departure; Proposed until approval; first ADR states the load | BMAD: Rule / Prevents; wshobson: lifecycle and index; BMAD: exit cost | **Partial**: missing an index, a reversibility / exit-cost line and a citable rule |
| Challenge / review | Blinded second opinion (no scores, shuffled candidates), required only for a close call, microservices, or a D3/F2 departure | gstack: mandatory minimum-change challenge; mattpocock: 3+ constrained designs; BMAD: rubric | **Partial**: ours is better blinded, but it is conditional |
| Cost and turns | About 8-9 question screens; one proposal. Our own token and time figures are not published (see Not verified) | BMAD whole-method builds: $6.58-$13.62 per run (CodeMySpec); gstack: heavy ledger | **Ours wins** |
| Stack neutrality | Procedure enforced: no favourite before scores; "a reason still true with another stack's name is not a reason"; team as a weighted need | alirezarezvani and gstack lean on popularity or "boring"; mattpocock is TS-flavoured | **Ours wins** |
| Greenfield vs existing code | Greenfield only, by design; existing code goes to the generated `architect` agent | mattpocock, gstack, wshobson C4 and alirezarezvani are all brownfield | Out of scope, but see the note at the end |
| Testability (evals) | 3 fixtures and a structural grader (`grade.py`); in our first local iteration both the old and the new skill passed every graded check | Few competitors publish evals; none found for mattpocock; gstack ships an autoplan checklist | **Ours wins on having them, but they do not discriminate** |
| Handoff to implementation | Machine-readable `project-profile.yaml` with exact option text and `source`; bootstrap skips answered ids; ADRs copied into repos | BMAD: AD-n ids that stories cite, conventions, contract index; gstack: parallel lanes | **Partial**: strong to bootstrap, weak to feature specs |

### Reviews and numbers quoted in the request

- **BMAD cost.** No source was found for a "$10 a run" figure. The only cost figure found is CodeMySpec's public evals (codemyspec.com/evals, seen 2026-12-24): BMAD 7.2.1 full-method builds of its Base CRM task cost **$6.58-$13.62 a run**. These are whole-method builds, not the architect step alone.
- **BMAD speed.** The Uvik SDD benchmark (uvik.net/spec-driven-development-benchmark, "last updated December 13, 2026") covered 50 Python tickets. BMAD's median spec phase was 28 min, the longest it measured (OpenSpec: 12 min). Its cost figures were not re-checked and are not quoted here.
- **BMAD qualitative.** "Limitations of BMAD Method" (asantos2000.github.io/blog/post-3/) calls the process rigid, with more ceremony than lighter tools. Its date was not checked.
- **mattpocock.** The only experience reports found are on aihero.dev (page updated 2026-08-24). That is Matt Pocock's own course site, so it is **not independent**:
  - positive: "a convenient way to get a thorough analysis";
  - negative: "borderline unusable" once grilling was added; "went in circles" on a legacy codebase.
  - I found no "reviewer who runs it weekly". The page recommends running it "every few days".
- **gstack.** I found no one-month review. The only first-hand mention is a Skool post saying plan-ceo-review and plan-eng-review are the author's most used (skool.com/ai-automation-insiders, date not checked). The rest are directory listings.
- **wshobson.** I found no reviews.
- **alirezarezvani.** I found no independent reviews. Tessl's registry shows an automated score of 92% (tessl.io/registry/skills/github/alirezarezvani/claude-skills/senior-architect). That is a tool score, not a review.

## Not verified

- The star counts first given in the request were approximate. The counts above replace them (GitHub API, 2026-12-24); mattpocock/skills has 356,710 stars.
- Independent reviews: none found for gstack `plan-eng-review`, the wshobson skills or alirezarezvani `senior-architect`. The only reports on mattpocock's skills are on the author's own course site. BMAD has one blog critique, date not checked.
- The "$10 a run" figure for BMAD: no source found. The only cost figure is CodeMySpec's $6.58-$13.62 a run.
- Whether gstack ships runnable evals for plan-eng-review: Tessl lists an evals page, which I did not open.
- How large BMAD's architect share of the CodeMySpec and Uvik costs is.
- The gsd discuss-phase licence (read locally only).
- Our own token use, run time and pass rates come from local eval runs that are not published. Re-run them before quoting any of them in a public file.
- Web search ran through one engine only (Firecrawl had no credits that day).

## Recommendation

Keep the core: scored, blinded, neutral stack choice that writes a machine-readable profile. No competitor does that, and it is the reason to use ours. Add the review depth the others have, in the order below. Each change is an idea borrowed, with its source and licence. No text is copied.

### Gaps in ours, ranked by impact

1. **Failure modes per part.** Idea from gstack `plan-eng-review` "Failure modes" (MIT).
   - Change: in `references/output.md`, add a "Failure modes" block to the proposal and to `docs/architecture.md`.
     - For each box in the diagram, give one realistic production failure (database down, queue backlog, payment webhook lost, VM lost), what the design does, and whether the user sees an error or nothing.
     - "Nothing visible and nothing handles it" goes to the top of Risks.
     - In `SKILL.md` 5c, add the check "every diagram box has a failure row".
   - Eval: on `telemetry-prd`, assert that architecture.md has a Failure modes section with one row per diagram node, and that the ingest path names a backlog or burst failure and its handling (queue or retry).
   - Add an LLM-judged assertion: "no failure row is generic".
2. **Requirement and NFR coverage table.** Ideas from BMAD rubric dimensions 2 and 5 (MIT) and spec-kit's NEEDS CLARIFICATION (MIT).
   - Change: in 5c, add a "Coverage" check.
     - Map each numbered PRD feature and each NFR with a number (users per hour, retention, downtime, response time) to the part or id that meets it.
     - Mark anything unmet "not covered: <why>".
     - An unknown number becomes "needs clarification" in Facts I assumed; never guess it.
     - Output: a table in `docs/architecture.md`; in the proposal, one line, "Coverage: N of M; not covered: ...".
   - Eval: on `rental-prd`, all 6 features plus the retention and peak-hour NFRs map. Assert that the 30-minute hold expiry maps to D8 and the 2-year photo retention to D10.
3. **Data flow and C4 level 1 and 2 diagrams.** Ideas from the C4 model as used by wshobson `c4-architecture` (MIT) and BMAD arch-spine's dependency flowchart (MIT). C4 itself is Simon Brown's public model.
   - Change: in `docs/architecture.md`, write a C4 context diagram (people and every external system the PRD names: payment gateway, email, devices) and a container diagram, both in Mermaid.
   - Add one sequence diagram for each of the 1-2 flows behind the weight-3 needs.
   - Keep the ASCII sketch in the proposal.
   - Eval: the grader counts 2 or more Mermaid blocks. On `rental-prd`, the context diagram names the payment gateway and email. On `telemetry-prd`, it names devices and the queue.
4. **Always-on challenge, not only on close calls.** Ideas from gstack's mandatory Scope Challenge (MIT), Ousterhout's "design it twice" (as used by mattpocock, MIT), and spec-kit's Complexity Tracking (MIT).
   - Change: in 5c, always run the "over-built / missed requirement / simpler design" subagent, not only in the listed cases.
   - For each part beyond the starting points (cache, queue, extra service), write "simpler alternative rejected because ...".
   - Keep the blinded stack ranking for the cases it covers today.
   - Eval:
     - a new over-build fixture: a small PRD that says "could reach millions some day". Expect no microservices or streams, and the simpler-alternative lines present;
     - every existing eval's `Checks:` line shows a second opinion that is not "none".
5. **Security, tenancy and data-residency row, and AI boundaries.** Ideas from BMAD arch-spine's AI section and the gstack architecture-review security bullet (both MIT).
   - Change: add a "Trust and data" area to the proposal table:
     - where personal data lives;
     - how tenants are kept apart when A5 is multi-tenant (where the tenant id is enforced);
     - that the F2/F3 region matches F9;
     - the secrets path (F7).
   - When AI1 is not None, add:
     - model calls never own auth or state;
     - a fallback when the model fails;
     - a monthly spend cap;
     - for RAG, the access check happens before retrieval.
   - Eval:
     - On `telemetry-prd` (GDPR, EU, multi-tenant), assert an EU region and a named tenant isolation point.
     - Add an AI/RAG fixture that asserts AI3/AI5 plus a spend cap and the pre-retrieval access check.
6. **Evals that discriminate.** Idea from skill-creator's with/without-skill baseline (Anthropic, Apache-2.0).
   - Change:
     - add a `without_skill` config;
     - add the fixtures named in items 4 and 5, plus a pressure fixture where the person pushes a favourite ("just use Next.js for everything"), with the expected result "shown as runner-up, still scored";
     - add LLM-judged assertions for the quality of failure modes, coverage and reasons ("no reason that fits any stack").
   - In our first local iteration both the old and the new skill passed every graded check, so the evals cannot show that a change helped.
   - Proof: `benchmark.json` shows a pass-rate delta greater than 0 against the baseline.
7. **ADRs that later work can cite, and reversibility.** Ideas from BMAD's AD-n Binds / Prevents / Rule and tech-evaluation lock-in (MIT), and the wshobson ADR lifecycle and index (MIT).
   - Change: in `output.md` ADRs, add a one-line **Rule** that feature specs cite by ADR number, and a **Reversibility** line (cheap / costly, plus the exit cost for D3 and F2). Also write `docs/adr/README.md` as an index.
   - Eval:
     - the D3 and F2 ADRs contain "Reversibility:";
     - the index lists every ADR;
     - `spec-shape-reviewer`, or a later spec, can cite a rule.
8. **Conventions that bind every repo, and deferred decisions.** Ideas from BMAD's consistency conventions and "explicitly deferred decisions" (MIT), and the "NOT in scope" output in gstack (MIT).
   - Change: when B2 is multi-repo or B4 exists, add to `docs/architecture.md`:
     - a short conventions table (API error shape, ID type, dates and time zone, how the auth token is sent);
     - a "Left to feature specs" list, each item with the trigger that reopens it.
   - Check `house-defaults.yaml` and the stack packs first. Any new default goes through `decide`.
   - Eval: on `telemetry-prd` (multi-repo), assert the conventions table exists and has no value that conflicts with house defaults.
9. **Fewer screens when the PRD already answers.** Idea from gsd discuss-phase's "skip what is decided" and BMAD's play-back opening (sources above).
   - Change: in Step 2, play back the facts the PRD gives on one screen ("confirm or change"), instead of asking them across 3 screens.
   - Eval: on `rental-prd`, the transcript shows 2 or fewer screens for Step 2; grade by counting screens in `transcript.md`.

### Where ours already wins

1. **Stack neutrality by procedure, not by intent.**
   - Needs and weights are fixed before scoring, with 4+ stacks in 4+ languages.
   - A reason that still holds with another stack's name in it is rejected.
   - Team languages are a weighted need, not a filter.
   - The second opinion sees shuffled candidates without scores.
   - No competitor does all of this. BMAD's tech-evaluation shares only the "weights before scores" rule, and only when someone picks that template.
2. **Machine-readable, checkable output.**
   - Exact questionnaire option text, with `source` and `assumed` flags, goes into `project-profile.yaml`.
   - Bootstrap then skips those questions, and a grader can check every answer.
   - No competitor's output feeds a generator.
3. **Load, cost and estimate honesty.**
   - Named load rules move each part away from its starting point.
   - Skipped load is carried as "assumed, not confirmed" into the first ADR.
   - Monthly cost comes only from prices looked up now, with the region; otherwise "cost not checked".
   - The design is checked against the hours estimate.
   - Only BMAD comes close, with numeric targets.
4. **Bounded cost.** One proposal and about 8-9 screens, versus $6.58-$13.62 BMAD runs and gstack's ledger procedure.

### Note on existing code

Our skill rightly stays greenfield. The generated `architect` agent in `agents/catalog.yaml` handles features inside existing code, and that is where the brownfield ideas belong:
- the deletion test and deep-module vocabulary (mattpocock, MIT);
- the eight red flags (gstack, from pstack, MIT);
- a C4 container view of the current code (wshobson, MIT).

Record any adoption through `decide`, and credit each source in ACKNOWLEDGMENTS.md if a file is adapted.

## Sources (all accessed 2026-12-24)

- GitHub API repo metadata: mattpocock/skills, garrytan/gstack, bmad-code-org/BMAD-METHOD, wshobson/agents, alirezarezvani/claude-skills, obra/superpowers, github/spec-kit
- Upstream files named in the Options table (default branch, read through `gh api`)
- https://codemyspec.com/evals
- https://uvik.net/spec-driven-development-benchmark/
- https://asantos2000.github.io/blog/post-3/
- https://www.aihero.dev/skills-improve-codebase-architecture
- https://www.skool.com/ai-automation-insiders/gstack-has-leveled-up-my-builds-considerably
- https://tessl.io/registry/skills/github/alirezarezvani/claude-skills/senior-architect
