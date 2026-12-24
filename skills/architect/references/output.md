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

Load: <each value> (confirmed by you | from the PRD | assumed, not confirmed)
Facts I assumed: <any Step 2 fact not given, or "none">
Risks: <2-4, most serious first>
Would change this: <the number or event that should trigger a review>
Project skeleton: <backend, frontend, mobile, infra: official generator <cmd> | template | by hand>
Checks: stack facts <...>; estimate <...>; cost <...>; second opinion <...>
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
- `source`: `user`, `prd`, `architect` or `default`. A choice the person made in an edit or through B8 is `user`; what changed because of it is `architect`.
- For questions the design affects but that are not in `answers.md`, write a `suggestions` entry (see `house-defaults.yaml`).

## docs/architecture.md

The accepted proposal with its stack comparison, and the diagram in Mermaid. If `docs/architecture.md` exists and this skill did not write it, write `docs/architecture-proposal.md` and say so.

## ADRs in docs/adr/

Number after the highest existing ADR. Write one each for: architecture style, stack, database, hosting, plus one for every other choice that left its starting point and is not covered by those four. The stack ADR holds the comparison, the runner-up and why it lost.

Use the `engineering:architecture` ADR format when that skill is installed, leaving out rows with no facts. Otherwise: Status, Context, Decision, Options considered, Consequences.

- Status is `Proposed` until the tech lead approves the profile.
- The first ADR states the load. If it was skipped: **"Load: assumed, not confirmed"**, and the number that should trigger a review.
