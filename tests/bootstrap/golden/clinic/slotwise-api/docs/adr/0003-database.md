# 0003. Database

- Status: Proposed
- Date: set when the status becomes Accepted

## Context

<!-- buildstrata:prose context: Why this database: the shape of the data, the load, the compliance and residency needs and the team's skills that point to it, with requirement IDs. Two to five sentences. -->
<!-- /buildstrata:prose -->

## Decision

- Primary database: PostgreSQL
- Data access: SQLAlchemy
- Cache: Redis / Valkey
- Search: Postgres full-text
- Rule: Add the one-line rule that feature specs cite for this ADR.

## Options considered

- PostgreSQL (chosen)
- Add each other database that was weighed, with one line on why it was not taken.

## Consequences

- Add what becomes easier and what becomes harder.
- Reversibility: Add cheap or costly, and the exit cost: what leaving PostgreSQL would take.
