# 0005. Hosting

- Status: Proposed
- Date: set when the status becomes Accepted

## Context

<!-- buildstrata:prose context: Why this cloud and this way of running the code: data residency, load, cost, the team's skills and the client's accounts that point to it, with requirement IDs. Two to five sentences. -->
<!-- /buildstrata:prose -->

## Decision

- Cloud: AWS
- Compute: Containers (ECS Fargate / Cloud Run / ACA)
- Infrastructure as code: Terraform
- Environments: dev + staging + prod
- Data residency: India
- Rule: Add the one-line rule that feature specs cite for this ADR.

## Options considered

- AWS (chosen)
- Add each other hosting option that was weighed, with one line on why it was not taken.

## Consequences

- Add what becomes easier and what becomes harder.
- Reversibility: Add cheap or costly, and the exit cost: what leaving AWS would take.
