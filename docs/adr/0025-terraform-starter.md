# 0025. A Terraform / OpenTofu starter for AWS, GCP and Azure

Status: Proposed

Date: 2026-12-27

## Context

F1 (infrastructure as code), F2 (cloud), F3 (compute), F4 (environments), F9 (region), F14 (logs), F15 (budget), K4 (backups) and D3 (database) were answered and then not generated: the infra repo held a README and nothing to plan. Every answer must give a working starting point, and the deploy workflows (ADR 0026) look for resources by name that something has to create. Research: [docs/research/2026-12-27-infra-starter.md](../research/2026-12-27-infra-starter.md).

## Decision

1. **Where and when.** F1 Terraform or OpenTofu with F2 AWS, GCP or Azure: the root of the `kind: infra` repo, or `infra/` of a single-repo monorepo with no infra repo. Any other F1 or F2: no code, a README TODO naming the answer.
2. **Layout A1.** One root module for every environment; `env/<env>.tfvars` and a partial backend file `env/<env>.<backend>.tfbackend` per F4 environment; a `bootstrap/` root with local state that a person applies once and then moves into the bucket it made (`make bootstrap-migrate`). Pins (engines, providers, modules, TFLint, Trivy, actions, the compose version) live in `data/infra.yaml` and reach templates as `pack.tf_*` values.
3. **Environments are named as the deploy workflows' GitHub environments**: `dev`, `qa`, `staging`, `production` (never `prod`). One GitHub environment then holds the infra and the deploy variables, and the `Environment` tag, the OIDC subjects and the names agree.
4. **AWS, by F3.** EC2 + Caddy (the default: Docker Compose in `/opt/<slug>` with `release.env`, user data that installs a pinned, hash-checked Compose, SSM instead of SSH), ECS Fargate (an ALB, a service and a container per app), PaaS falls back to Fargate with an App Runner note, EKS and Lambda as skeletons. RDS from D3 with K4's retention, and a copy in the F9 second region when K4 asks for it; a budget (F15); log groups with F14's retention.
5. **Names the deploy workflows look for**: one ECR repository per app, `<slug>-<app>`, shared by every environment and created in `bootstrap/` (immutable tags, scan on push, keep the last N), so an image built once is promoted; ECS service `<slug>-<app>`, container `<app>`, cluster `<slug>-<env>` (the `ECS_CLUSTER` variable); database `<slug>-<env>` (`DB_INSTANCE_ID`); instance tags `App` and `Environment`. GCP: Cloud Run services `<slug>-<app>`, one Artifact Registry repository. Azure: Container Apps `<slug>-<app>` in `<slug>-<env>-rg`, one registry.
6. **GCP and Azure are lighter**: plain `google_*` and `azurerm_*` resources, not the Google modules or the Azure Verified Modules. The AVMs are 0.x (inputs change in minor releases) and the Google modules add a layer the starter does not need; plain resources are easier to read and to narrow later.
7. **CI identities, by OIDC only, one set per environment** (the immutable-id subject `repo:<owner>@<id>/<repo>@<id>:...`):
   - *plan* identities read only. Each is limited to its own environment's state; on AWS an explicit Deny stops `ReadOnlyAccess` from reading another environment's state, any secret value, or private SSM parameters.
   - *apply* identities never get AdministratorAccess. On AWS each has a scoped policy and a permissions boundary. The boundary is capped to the services this root uses and its own state. It forbids IAM users and keys, any role without the boundary, removing or changing the boundary, IAM outside `<slug>-<env>-*`, and anything tagged with another environment (`aws:ResourceTag` and `aws:RequestTag` on `Environment`, and other environments' RDS-managed secrets). Every role the root creates carries the boundary. On Azure an apply identity is Contributor on its own resource group, plus a conditional right to grant one role to one identity. On GCP it has roles on its environment's project.
   - *deploy* identities can do exactly what the deploy workflow calls (push images; update the services; run the migration task; SSM commands to the tagged servers; the pre-migration snapshot), for that environment's resources. They are trusted in the app repos (`deploy_repos`) for `<env>`, and for `<env>-migrations` only when that environment is listed in `migration_approval_environments`, after it has required reviewers and a deployment-branch rule.
   - GCP: one project per environment, none of them the bootstrap project (a precondition stops the bootstrap otherwise). The state bucket's IAM policy is set authoritatively, so GCS's `projectViewer:` and `projectEditor:` convenience bindings cannot read every environment's state. Plan identities get narrow viewer roles, not `roles/viewer`.
   - Azure: plan identities only read their state blob (CI plans with `-lock=false`); apply identities write it through a custom role with blob data actions only. Production pulls from its own registry, into which only production's deploy identity imports images by digest; the other deploy identities push to a shared registry.
   - Pull requests plan every environment but production. Production is planned on `main`, in a job behind the production environment's rules, with its own plan identity.
8. **CI** (`.github/workflows/infra.yml`): a credential-free check job (fmt, validate, TFLint, Trivy) on every change; plan and apply skip with a notice until their variables exist, so the first push is green. Actions pinned to full SHAs.
9. **Tools**: Terraform or OpenTofu, TFLint and Trivy go into `data/repo-tools.yaml` (`answers`, gated on `pack.tf_engine`), so `mise.toml` (ADR 0027) and `scripts/check-tools.sh` pin them at `data/infra.yaml`'s versions. The engine is a setup tool in an infra repo.

## Options considered

- A2 (a folder per environment): easy to read, but the environments drift. A3 (workspaces): one backend, harder to keep production's state and roles apart.
- AdministratorAccess on the apply role with a TODO (the research note's first draft): one stolen token owns the account. Replaced by the scoped policy and boundary.
- One plan role for every environment: a pull request could read production's state. Replaced by one per environment, and none for production on pull requests.
- The Azure Verified Modules and the Google modules: see 6.

## Consequences

- An infra repo can plan on day one once a person runs the bootstrap and fills in `bootstrap.tfvars` and the `CHANGE_ME` in each backend file (the bootstrap README).
- The apply rights are narrow, so a new kind of resource needs its service added (`local.services` in `bootstrap/` on AWS). That is intended: the README says to widen per service and never to AdministratorAccess. One cloud account (or project, or subscription) per environment is stronger still, and the README says so.
- Not run against a real cloud: `validate`, TFLint and Trivy pass on every render, but IAM conditions (the tag denies, the Azure ABAC conditions) are checked only by reading. The first trial apply checks them.
- The deploy workflows and this starter must keep the same names; tests/bootstrap/test_infra.py pins them on the infra side.
