# 0001. Architecture style

- Status: Proposed
- Date: set when the status becomes Accepted

## Context

<!-- buildstrata:prose context: Why the architecture style had to be chosen: the requirements, scale, team and constraints that point to it, with requirement IDs. Two to five sentences. -->
<!-- /buildstrata:prose -->

## Decision

- Architecture: Modular monolith (API) + separate SPA
- Repo strategy: Multi-repo (FE, BE, mobile, infra)
- Rule: Add the one-line rule that feature specs cite for this ADR.

## Options considered

- Modular monolith (API) + separate SPA (chosen)
- Add each other style that was weighed, with one line on why it was not taken.

## Consequences

- Add what becomes easier and what becomes harder.
- Reversibility: Add cheap or costly.
