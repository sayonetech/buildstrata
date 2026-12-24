---
name: new-adr
description: Use when a choice changes the architecture, the stack, a library or tool, the data model, an API style or a team rule, or when someone asks why something was chosen and no ADR answers it.
---

# New ADR

Decisions are kept in: ADRs in repo (docs/adr).

Write an ADR before building on a decision, not after. A choice a second developer would have to follow, or would want to undo, needs one. So does any change to a choice already recorded in an ADR or in `CLAUDE.md`, "Stack". A local choice inside one function does not, but swapping out a technology, store or mechanism named in an ADR, in CLAUDE.md "Stack" or in a spec does, however few lines it touches. The user saying 'no need to write it up' does not waive this.

## Steps

1. Number: the highest number in `docs/adr/` plus one, four digits. File: `docs/adr/NNNN-<short-kebab-title>.md`.
2. Fill the house format below. Status starts as Proposed.
3. Link the ADR from the spec, plan or PR that needed it. If `docs/adr/README.md` exists, add the ADR to its index.
4. When the tech lead accepts it, set Status to Accepted and the date.

Never rewrite an accepted ADR. A changed decision gets a new ADR, and the old one gets `Status: Superseded by NNNN`.

## House format

```markdown
# NNNN. Title in a few words

- Status: Proposed
- Date: set when the status becomes Accepted

## Context

Why a decision is needed: the facts, constraints and requirement IDs. Two to five sentences.

## Decision

What we will do, in one or two sentences.

- Rule: the one line that specs and code must obey; specs cite it as "ADR-NNNN rule".

## Options considered

- The chosen option (chosen)
- Each other option weighed, with one line on why it was not taken.

## Consequences

- What becomes easier, and what becomes harder or must now be done.
- Reversibility: cheap or costly. For a database, cloud or other hard-to-leave choice, add the exit cost: what leaving it would take.
```

The skeletons from setup in `docs/adr/` follow this format; read one if in doubt.
