# Output formats

## Proposal (Step 5c)

Keep table cells under about 15 words; split an area into more rows when needed.

```
Proposal 1: <one line naming the design>

<ASCII diagram, about 10 lines>

Stack comparison (score x weight; 2 natural fit, 1 with work, 0 poor)
| Need, with its source | Weight | <one column per candidate, 4 or more> |
Total ...
Facts behind the 2s and 0s: <one short line per need>
Winner: <stack>, because <the one or two deciding needs>. <"Close call" / "Toss-up" and what decided it>
Removed first: <stacks that could not work, and why, or "none">

| Area (ids) | Choice | Why | Runner-up, and why it lost |
Architecture (B1, B2, B5; B3, B4, B6 when they apply; any live-connection server or device broker)
Frontend (C2, C3, C5, C6)
Backend (D1, D2, D4, D7, D8)
Data (D3, D5, D6, D10, D13)
Hosting (F1, F2, F3, F7)
Load testing (H7)
Mobile (E2, E7) and AI (AI3, AI5, AI13), when they apply
Trust and data (the Step 5c rows, each citing its ids)

Failure modes
| Part (one row per part in the diagram) | Realistic failure | What the design does | What the person sees |
Beyond the starting points: <part>: simpler alternative rejected because <fact> (one line each, or "none")

Coverage: <N> of <M>; not covered: <items, or "none">
Load: <each value> (confirmed by you | from the PRD | assumed, not confirmed)
Facts I assumed: <any Step 2 fact not given, and each needed number marked "needs clarification", or "none">
Risks: <2-4, most serious first; a failure nobody sees and nothing handles comes first>
Would change this: <the number or event that should trigger a review>
Project skeleton: <backend, frontend, mobile, infra: official generator <cmd> | template | by hand>
Checks: stack facts <...>; estimate <...>; cost <...>; second opinion <stack ranking, if run; challenge: what it found, what changed>
```

## project-profile.yaml (Step 7)

Merge into the existing file; never change an answer whose source is `user` or `prd`.

```yaml
status: draft            # the tech lead approves the profile, not this skill
approved_by: null
answers:
  A19: {value: "50-500", source: default, assumed: true}
  A5:  {value: "Multi-tenant (shared DB, tenant id)", source: user}
  B1:  {value: "<option>", source: architect}
  B2:  {value: "<option>", source: architect, confirmed: true, asked_with: {C1: "Yes", E1: "No"}}   # kept on its own screen (Step 7)
  C5:  {value: "Other", other: "Pinia", source: architect}
  G1:  {value: ["GDPR", "SOC 2"], source: prd}     # multi-select answers are lists
  B10: {value: "Accept", source: user}
suggestions:             # still asked, with this option pre-selected
  K4: {value: "...", why: "A22 is under 5 minutes a month"}
stack_comparison:        # the scores shown, so a reviewer can check them
  needs: [{need: "...", source: "PRD: '...'", weight: 3}]
  totals: {"<stack>": 0}
  close_call: false
scaffold:                # information only, never a reason for a choice
  backend: {way: "official generator", command: "..."}
```

- Save facts, load answers and limits too (A18-A22, B7-B10, B12; B11 once answered).
- `value` is option text copied exactly from `data/questionnaire.yaml`. Bracketed names are examples: "VMs with Docker (EC2 + Caddy)" is also the value for a VM on another cloud. Anything else: `value: "Other"` with `other`. `other` may also add detail to a normal value.
- `source`: `user`, `prd`, `architect`, `default` or `implied` (written by bootstrap only). A choice the person made in an edit or through B8 is `user`; what changed because of it is `architect`.
- B2, F1, F2 and F3 whose value comes from the requirements also carry `quote`, the requirement's own sentence: their screen shows it (Step 7).
- For questions the design affects but that are not in `answers.md`, write a `suggestions` entry (see `house-defaults.yaml`).

## Diagrams

One diagram, two drawings: the proposal's ASCII sketch and the Mermaid container diagram in `docs/architecture.md` show the same parts with the same names. Failure modes have one row per part: every container and external system; people need none. Name each row's part as its diagram label.

## docs/architecture.md

The accepted proposal with its stack comparison, then these sections, each a `##` heading with exactly the name in bold below (`## Context`, `## Containers`, `## Main flows`, `## Failure modes`, `## Coverage`, `## Trust and data`, `## Beyond the starting points`), never a plain line or a bold label: reviewers and checks find a section by its heading. If `docs/architecture.md` exists and this skill did not write it, write `docs/architecture-proposal.md` and say so.

- **Context**: a Mermaid `C4Context` diagram: the people (roles from the PRD) and every external system the PRD names (payment gateway, email or SMS provider, devices, identity provider, model API).
- **Containers**: a Mermaid `C4Container` diagram: the proposal's ASCII sketch redrawn (see Diagrams).
- **Main flows**: one Mermaid `sequenceDiagram` for each of the 1-2 flows behind the weight-3 needs.
- **Failure modes**: the proposal's table (see Diagrams).
- **Coverage**: `| PRD item | Met by (part or id) | Note |`, one row per numbered feature and per NFR with a number. Quote the item ("Reset links expire after 15 minutes"); name the id that meets it (a timed job is D8, kept files D10); an unmet item says `not covered: <why>`.
- **Trust and data**: the proposal's rows.
- **Beyond the starting points**: the `simpler alternative rejected because` lines, or "none". The section is always there.

If the person's viewer does not render Mermaid (C4 support is still experimental), the Mermaid source still stands as the record.

## ADRs in docs/adr/

Number after the highest existing ADR. Write one each for: architecture style, stack, database, hosting, plus one for every other choice that left its starting point and is not covered by those four. The stack ADR holds the comparison, the runner-up and why it lost.

Use the `engineering:architecture` ADR format when that skill is installed, leaving out rows with no facts. Otherwise: Status, Context, Decision, Options considered, Consequences. Either way, add:

- **Rule**, at the end of Decision: `- Rule: <one line a feature spec can obey>`, such as "Every query on tenant data goes through the tenant-scoped repository". Feature specs cite it as "ADR-0003 rule".
- **Reversibility**, at the end of Consequences: `- Reversibility: cheap | costly`. For the database (D3) and hosting (F2) ADRs add the exit cost: `- Reversibility: cheap | costly; exit cost: <what leaving it would take>`.
- Status is `Proposed` until the tech lead approves the profile.
- Each Decision line names the ids it records, such as `- Database (D3): ...`: at approval, bootstrap turns an ADR `Accepted` when every answer its Decision records equals the profile's current confirmed answer, whatever its source (`user`, `prd`, `architect`, `default` or `implied`); it stays `Proposed` only when an answer it records no longer matches.
- The first ADR states the load. If it was skipped: **"Load: assumed, not confirmed"**, and the number that should trigger a review.

### docs/adr/README.md

An index: `| ADR | Title | Rule |`, one row per ADR file in `docs/adr/`, each linked by file name. No status column: the ADR files hold their status. Add any ADR that is already there.
