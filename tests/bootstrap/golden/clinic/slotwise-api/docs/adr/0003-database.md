# 0003. Database

- Status: Accepted
- Date: 2026-12-24

## Context

<!-- buildstrata:prose context: Why this database: the shape of the data, the load, the compliance and residency needs and the team's skills that point to it, with requirement IDs. Two to five sentences. -->
<!-- /buildstrata:prose -->

## Decision

- Primary database: PostgreSQL
- Data access: SQLAlchemy
- Cache: Redis / Valkey
- Search: Postgres full-text
<!-- buildstrata:prose rule: One line, "- Rule: <the rule feature specs cite for this ADR>", from the requirements and the answers in the profile; "- Rule: TODO: <what is missing>" when they give none. -->
<!-- /buildstrata:prose -->

## Options considered

- PostgreSQL (chosen)
<!-- buildstrata:prose options: One line per other database the requirements or the architecture discussion weighed, with why it was not taken, as "- <option>: <why not>"; "- TODO: the options weighed" when the sources name none. -->
<!-- /buildstrata:prose -->

## Consequences

<!-- buildstrata:prose consequences: Lines "- <what becomes easier or harder>" from the requirements, then "- Reversibility: <cheap or costly>; exit cost: what leaving PostgreSQL would take". Write TODO: for what the sources do not say. -->
<!-- /buildstrata:prose -->
