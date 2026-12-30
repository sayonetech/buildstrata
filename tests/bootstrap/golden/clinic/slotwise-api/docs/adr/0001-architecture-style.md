# 0001. Architecture style

- Status: Accepted
- Date: 2026-12-24

## Context

<!-- buildstrata:prose context: Why the architecture style had to be chosen: the requirements, scale, team and constraints that point to it, with requirement IDs. Two to five sentences. -->
<!-- /buildstrata:prose -->

## Decision

- Architecture: Modular monolith (API) + separate SPA
- Repo strategy: Multi-repo (FE, BE, mobile, infra)
<!-- buildstrata:prose rule: One line, "- Rule: <the rule feature specs cite for this ADR>", from the requirements and the answers in the profile; "- Rule: TODO: <what is missing>" when they give none. -->
<!-- /buildstrata:prose -->

## Options considered

- Modular monolith (API) + separate SPA (chosen)
<!-- buildstrata:prose options: One line per other style the requirements or the architecture discussion weighed, with why it was not taken, as "- <option>: <why not>"; "- TODO: the options weighed" when the sources name none. -->
<!-- /buildstrata:prose -->

## Consequences

<!-- buildstrata:prose consequences: Lines "- <what becomes easier or harder>" from the requirements, then "- Reversibility: <cheap or costly>". Write TODO: for what the sources do not say. -->
<!-- /buildstrata:prose -->
