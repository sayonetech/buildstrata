# 0005. Hosting

- Status: Accepted
- Date: 2026-12-24

## Context

<!-- buildstrata:prose context: Why this cloud and this way of running the code: data residency, load, cost, the team's skills and the client's accounts that point to it, with requirement IDs. Two to five sentences. -->
<!-- /buildstrata:prose -->

## Decision

- Cloud: AWS
- Compute: Containers (ECS Fargate / Cloud Run / ACA)
- Infrastructure as code: Terraform
- Environments: dev + staging + prod
- Data residency: India
<!-- buildstrata:prose rule: One line, "- Rule: <the rule feature specs cite for this ADR>", from the requirements and the answers in the profile; "- Rule: TODO: <what is missing>" when they give none. -->
<!-- /buildstrata:prose -->

## Options considered

- AWS (chosen)
<!-- buildstrata:prose options: One line per other hosting option the requirements or the architecture discussion weighed, with why it was not taken, as "- <option>: <why not>"; "- TODO: the options weighed" when the sources name none. -->
<!-- /buildstrata:prose -->

## Consequences

<!-- buildstrata:prose consequences: Lines "- <what becomes easier or harder>" from the requirements, then "- Reversibility: <cheap or costly>; exit cost: what leaving AWS would take". Write TODO: for what the sources do not say. -->
<!-- /buildstrata:prose -->
