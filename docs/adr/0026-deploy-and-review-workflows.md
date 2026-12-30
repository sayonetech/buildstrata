# 0026. Deploy, rollback, release and Claude review workflows in generated repos

Status: Proposed

Date: 2026-12-27

## Context

With N1 = GitHub Actions a generated repo got CI only: N4 (deploy flow), N6 (migrations), N7 (releases), N8 (rollback), N3's Claude review and K1's deploy and rollback runbooks were answered and then not generated. A repo must also stay green on its first push, before any cloud account, role or secret exists. Research: [docs/research/2026-12-27-deploy-and-review.md](../research/2026-12-27-deploy-and-review.md).

## Decision

In a repo that runs an app (kind `backend`, `web` or `apps`, with a stack pack) and N1 = GitHub Actions:

1. **`deploy.yml`**, a reusable workflow (`workflow_call` and `workflow_dispatch`, input `environment`): a `config` job, then `build` (each app's image once, tagged with the commit SHA, skipped when that tag is already in ECR), `migrate` (an RDS snapshot and its wait, then the pack's migration in the new image as a one-off: an ECS task, or `docker compose run` over SSM; N6 "Manual approval step" puts it in a `<environment>-migrations` environment), `deploy` per F2 x F3 (`data/deploy.yaml`: ECS Fargate, EC2 + Docker over SSM, ECS Express Mode for AWS "PaaS", Cloud Run, Azure Container Apps), then a smoke check of `/readyz` (a web app: its health path). `concurrency: deploy-<environment>`, never cancelled. Kubernetes, serverless and the other F3 build and push the image, then stop at a "set this up" step. Vercel / Netlify, DigitalOcean and On-prem, and F11 without a Dockerfile, get no deploy workflow, only a TODO in `docs/deploy.md` and the README.
2. **Callers per N4**: `deploy-main.yml` runs after a green CI run of a push to `main` (`workflow_run`) and deploys staging (or production for "Merge to main deploys prod"). Production deploys from `release.yml` (release-please, N7 "Semantic version tags") when `release_created` is true, because a tag release-please makes with `GITHUB_TOKEN` never starts a workflow; with another N7 a pushed `v*` tag starts `deploy-production.yml`. "Manual deploy" generates no caller.
3. **`rollback.yml`**: `workflow_dispatch` with an environment and an image tag; it checks the image exists, puts it back on every app, and smoke-checks. On production it takes the SHA of a commit on the default branch, as `deploy.yml` does, and puts back the digest that commit's own production build recorded, so a rollback puts back only what production ran ([ADR 0048](0048-production-deploys-by-digest.md)). No migration step: the rule "expand, then contract" is written into the generated `CLAUDE.md` (the db-migration skill and the Claude review prompt say it too).
4. **`claude-review.yml`** when N3 includes the Claude review (every repo with GitHub Actions, not only app repos): `pull_request` only, drafts and fork PRs skipped, `contents: read`, `pull-requests: write`, `id-token: write`, `anthropics/claude-code-action` at its pinned SHA, `--max-turns 15` and four allowed tools. Not a required check.
5. **A new repo stays green**: `config` reads one repository variable per cloud (`AWS_REGION`, `GCP_PROJECT_ID`, `AZURE_SUBSCRIPTION_ID`); until it is set, every job that touches the cloud is skipped with a notice. The Claude review skips itself until `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` exists. Once deploys are on, a missing role, URL or database identifier fails the job with its name, and no migration runs without a backup.
6. **OIDC only**, one role (or service account, or federated identity) per environment, scoped by the environment subject, in the immutable-ID form `repo:<owner>@<id>/<repo>@<id>:environment:<name>` that repos created after 2026-07-15 get. Every cloud job runs in the environment.
7. **Docs**: `docs/deploy.md` (how a change reaches each environment and the first-deploy checklist: cloud account, infra state, the names the workflows expect, OIDC, environments and their plan limits, variables, domain, run-time secrets), and, when K1 includes runbooks, `docs/runbooks/deploy.md` and `docs/runbooks/rollback.md` in the OPS07-BP03 shape (purpose, tools, permissions, owner, escalation, last tried, steps).
8. **One registry for every environment** on AWS and GCP (one ECR repository per app, made by the infra `bootstrap/`; one Artifact Registry repository); Azure's starter gives production its own registry, which the other environments cannot push to. Reason: an image is built once, from one commit, and promoted from staging to production unchanged; a second registry per environment would mean copying the image and a second set of pull rights. What it costs: staging's role can push a tag that production could later deploy. Two checks close the gap that matters: production deploys and rolls back only tags that are commits on the default branch (`deploy.yml`, `rollback.yml`), and tags are immutable in ECR, so a tag already pushed cannot be replaced. Amended by [ADR 0048](0048-production-deploys-by-digest.md) (#160): staging's role could push an image under the SHA of a merged commit before production built it, so production now builds its own image and deploys the digest that build recorded, never a tag.
9. Every action is pinned to the full SHA in the research note, every checkout has `persist-credentials: false`, the top level grants `contents: read` only, and workflow expressions reach shell steps only through `env`. The release-image migration command per pack lives in `data/deploy.yaml`, not in the packs: a pack's `migrate` runs on a developer machine.

## Options considered

- `on: push: tags` for production with release-please: never fires (the note's finding).
- A `deploy-staging` job inside `ci.yml`: it would need the list of CI jobs N2 makes; `workflow_run` on CI says "after CI passed" once.
- GHCR for every cloud: ECS then needs a long-lived pull secret. SSH to EC2: an open port and a key in GitHub. App Runner: closed to new customers.
- A separate build role without an environment: one approval fewer on a public repo with reviewers, but two roles to set up; one role per environment won.
- `pull_request_target` for Claude review: base-repo secrets with PR code in reach.

## Consequences

- A brand-new repo's first push is green; deploys start once `docs/deploy.md` is done.
- On a repo where production has required reviewers, each job (build, migrate, deploy) asks for approval.
- The infra (F1) must create resources with the names the workflows use (`<slug>-<app>` repositories and services, the `App` and `Environment` instance tags, `/opt/<slug>/docker-compose.yml`); `docs/deploy.md` lists them.
- Not run against a real cloud yet: the first staging deploy of a trial project checks it. GCP and Azure migrations, N8 blue/green and canary, Kubernetes and serverless deploys remain "set this up" steps.
