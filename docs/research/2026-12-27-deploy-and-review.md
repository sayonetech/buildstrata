# Which GitHub Actions workflows does a generated repo get for deploy (N4, N6, N8), Claude review (N3), runbooks (K1) and feature flags (N9)?

Date: 2026-12-27   Needs: when N1 = GitHub Actions, the generated repo deploys and rolls back the way N4, N6 and N8 promise, for each F2 cloud and F3 compute option; no long-lived cloud keys in GitHub (OIDC only); every action pinned by full commit SHA with a version comment, `persist-credentials: false`, least `permissions:` (house style of `templates/common/.github/workflows/ci.yml.tmpl`); works on a private repo on GitHub Free or Team where possible, and says plainly what needs a paid plan; Claude reviews every PR when N3 asks for it, without exposing secrets to fork PRs; K1's deploy and rollback runbooks exist beside the incident runbook; N9's default ("Simple flag table in our own DB") gets a minimal module. Options not covered by a working generator write a "set this up" step, as ci.yml.tmpl already does, so no job pretends to work.

## Options

### Registry for the image

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| **Cloud registry of F2: ECR (AWS), Artifact Registry (GCP), ACR (Azure)** | Same IAM/OIDC login as the deploy; ECR can make tags immutable ([ECR docs](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-tag-mutability.html)); images stay in the workload's region | Service terms | Yes |
| GHCR | Needs no cloud login, but ECS then needs `repositoryCredentials` in Secrets Manager to pull ([ECS private auth](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/private-auth.html)): one more long-lived secret | Service terms | Yes |

Use the cloud registry for AWS, GCP and Azure; GHCR only where F2 has no registry of its own (DigitalOcean, On-prem).

### Deploy step per F3 (and F2)

| F3 option | AWS | GCP | Azure | Facts that matter |
|---|---|---|---|---|
| Containers (ECS Fargate / Cloud Run / ACA) | `amazon-ecs-render-task-definition` + `amazon-ecs-deploy-task-definition` with `wait-for-service-stability: true` | `deploy-cloudrun` v3.0.1 | `azure/login` + `az containerapp update --image` (the ACA action is still at a floating `v2` from 2023) | ECS's circuit breaker can roll a failed rolling update back to the last `COMPLETED` deployment ([ECS docs](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/deployment-circuit-breaker.html)) |
| VMs with Docker (EC2 + Caddy), the F3 default | SSM `send-command` with `AWS-RunShellScript`: `docker compose pull && docker compose up -d` on instances found by tag | SSH (no SSM) | SSH | SSM needs no inbound port 22 and no SSH key in GitHub; the agent is preinstalled on Amazon Linux 2023 and Ubuntu 22.04/24.04 AMIs ([SSM docs](https://docs.aws.amazon.com/systems-manager/latest/userguide/ami-preinstalled-agent.html)) |
| PaaS (App Runner / App Service) | **App Runner is closed to new customers; AWS recommends ECS Express Mode** ([App Runner docs](https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html)); `aws-actions/amazon-ecs-deploy-express-service` v1.3.0 | - | App Service: not researched here | Express Mode creates the Fargate service, ALB, TLS and scaling from an image and two roles, no extra charge ([ECS docs](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-overview.html)) |
| Kubernetes, Serverless functions | out of scope for this note | | | Write a "set this up" job |
| F2 = Vercel / Netlify | Their git integration deploys; no deploy workflow | | | |

### N3 Claude review

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| **`anthropics/claude-code-action` v1.0.298 with a review `prompt` on `pull_request`** | Official; write-access check on the actor; skips fork PRs by default; restricts commands on PRs from authors without write access ([security.md](https://github.com/anthropics/claude-code-action/blob/v1.0.298/docs/security.md)) | MIT | Yes (v1.0.298, 2026-12-12; pushed 2026-12-24) |
| Same action, `plugins: code-review@claude-plugins-official` and prompt `/code-review --comment` | Multi-agent review with confidence filter ([plugin README](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/code-review)); more tokens per PR | per plugin LICENSE | Yes |
| `pull_request_target` workflow | Runs with base-repo secrets; dangerous if it checks out the PR head ([security.md](https://github.com/anthropics/claude-code-action/blob/v1.0.298/docs/security.md)) | - | - |

### N9 feature flags (options from `data/questionnaire.yaml`)

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| **Simple flag table in our own DB** (N9 default) | A table and a helper; no new service. Mature per-stack libraries exist: django-waffle 6.0.0 (2026-12-12), Flipper 1.5.1 for Rails (2026-12-01) | BSD-3-Clause; MIT | Yes |
| Unleash | Self-hosted server; **the repo now reports AGPL-3.0** ([repo](https://github.com/Unleash/unleash), v8.4.0, 2026-12-10) | AGPL-3.0 | Yes |
| OpenFeature + flagd (not a questionnaire option; a later swap path) | Vendor-neutral SDK API; flagd core v0.20.0, 2026-12-24 | Apache-2.0 | Yes |
| LaunchDarkly, PostHog flags | SaaS; PostHog repo licence reported as NOASSERTION (mixed MIT and `ee/`) | Proprietary / mixed | Yes |

## Findings

### Pinned versions (GitHub API, seen 2026-12-27)

| Action | Version | Full SHA | Licence |
|---|---|---|---|
| aws-actions/configure-aws-credentials | v6.3.3 (2026-12-15) | `789683517d297d8e6dae7a179e3ab5483a61a739` | MIT |
| aws-actions/amazon-ecr-login | v2.2.1 (2026-12-11) | `4e2d8e39d7a39068ab482ed3757ebcfbe06f5e47` | MIT |
| aws-actions/amazon-ecs-render-task-definition | v1.9.2 (2026-12-22) | `312c0ac6c469114106a46ec75c89d84f232c0ddc` | MIT |
| aws-actions/amazon-ecs-deploy-task-definition | v2.6.5 (2026-12-21) | `9063232df05ea8445e5f7a43715a5e9b8a5cfa9f` | MIT |
| aws-actions/amazon-ecs-deploy-express-service | v1.3.0 (2026-12-18) | `fac9328e4cb23fdf572526b66626700cae2dfa39` | MIT-0 |
| docker/setup-buildx-action | v4.4.1 (2026-09-16) | `f87e5991a6d7451dcb8d9637bfbc97413f497069` | Apache-2.0 |
| docker/login-action | v4.8.0 (2026-11-05) | `8aa5831fb8d48d8f76594c7ddde61ae58019f550` | Apache-2.0 |
| docker/metadata-action | v6.2.0 (2026-07-02) | `dc802804100637a589fabce1cb79ff13a1411302` | Apache-2.0 |
| docker/build-push-action | v7.4.0 (2026-09-15) | `c3c9e263c25d99ce0380d002d59b67737d91b0dc` | Apache-2.0 |
| google-github-actions/auth | v3.1.0 (2026-12-18) | `9f7340860df7cdfaba9f643d21e26ff0024a5e77` | Apache-2.0 |
| google-github-actions/setup-gcloud | v3.0.1 (2025-08-28) | `aa5489c8933f4cc7a4f7d45035b3b1440c9c10db` | Apache-2.0 |
| google-github-actions/deploy-cloudrun | v3.0.1 (2025-09-03) | `2028e2d7d30a78c6910e0632e48dd561b064884d` | Apache-2.0 |
| azure/login | v3.1.1 (2026-12-21) | `dd104cccd42cbd608de2c6d3d0c5822097a29b4e` | MIT |
| azure/container-apps-deploy-action | v2 only (2023-10-17, no patch tags) | `8dff69dac3367c32ceb2690d8f13adbeab462703` | MIT |
| anthropics/claude-code-action | v1.0.298 (2026-12-12; `v1` points at the same commit) | `bbf0250c9672175517039bce8e01e0ec1dfc7b23` | MIT |
| googleapis/release-please-action | v5.0.4 (2026-12-18) | `27f1e904f8f8f51ba798e71484ab92895a74d0dc` | Apache-2.0 |
| awslabs/amazon-app-runner-deploy | v2.5.2 (last push 2025-11-17) | `bcc9986d25f66e274d0f07af6dd6bfc91609cbc0` | MIT-0 (do not use: App Runner closed to new customers) |

Sources: `gh api repos/<repo>/releases/latest` and `repos/<repo>/commits/<tag>`, seen 2026-12-27.

### GitHub environments and OIDC

- Environments give required reviewers (up to 6, one approval), wait timers, deployment branch and tag rules, and environment secrets. **On GitHub Free, Pro or Team, required reviewers and wait timers work only in public repos; branch/tag rules and environment variables work in private repos on Pro or Team; environment secrets in private repos need Pro, Team or Enterprise** ([GitHub docs](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments), seen 2026-12-27). So a private repo on Team cannot gate prod with a reviewer; the gate must come from who may push a release tag (tag ruleset) or run `workflow_dispatch`.
- A job that names an environment gets the OIDC subject `repo:ORG/REPO:environment:NAME`; without an environment, `ref:refs/heads/...` or `ref:refs/tags/...` ([OIDC reference](https://docs.github.com/en/actions/reference/security/oidc), seen 2026-12-27). Scoping the cloud role to the environment ties prod credentials to the prod environment's rules.
- **Repos created after 2026-07-15 get immutable IDs in the subject: `repo:octo-org@123/octo-repo@456:...`** ([GitHub changelog](https://github.blog/changelog/2026-04-23-immutable-subject-claims-for-github-actions-oidc-tokens/), updated 2026-06-10, seen 2026-12-27). Every repo Buildstrata generates is new, so trust policies must use this form. configure-aws-credentials' README shows the same form ([README](https://github.com/aws-actions/configure-aws-credentials/blob/v6.3.3/README.md), seen 2026-12-27).
- AWS OIDC: trust policy on `token.actions.githubusercontent.com` with `aud = sts.amazonaws.com` and a `sub` condition; workflow needs `id-token: write`; `role-to-assume` and `aws-region` inputs ([README](https://github.com/aws-actions/configure-aws-credentials/blob/v6.3.3/README.md), seen 2026-12-27).
- GCP: `google-github-actions/auth` prefers Direct Workload Identity Federation (`workload_identity_provider`, no service account key); `token_format: access_token` with a service account when a Docker login token is needed ([README](https://github.com/google-github-actions/auth/blob/v3.1.0/README.md), seen 2026-12-27).
- Azure: `azure/login` with OIDC (`client-id`, `tenant-id`, `subscription-id`) is recommended; pass only `secrets.*`/`vars.*` into those inputs, never event text; v2 is maintenance-only, v3 supported ([README](https://github.com/azure/login/blob/v3.1.1/README.md), seen 2026-12-27).
- **Tags or releases made with `GITHUB_TOKEN` do not start other workflows.** release-please (N7 default) uses `GITHUB_TOKEN`, so its release tag will not fire an `on: push: tags` deploy ([release-please-action README](https://github.com/googleapis/release-please-action/blob/v5.0.4/README.md), seen 2026-12-27). The deploy must run as a job in the release workflow, gated on the `release_created` output, or be a reusable workflow that the release workflow calls.

### Deploy steps per target

- ECR login: `amazon-ecr-login` v2 masks the Docker password by default ([README](https://github.com/aws-actions/amazon-ecr-login/blob/v2.2.1/README.md), seen 2026-12-27).
- ECS: render the task definition with the new image, then deploy with `wait-for-service-stability: true` ([README](https://github.com/aws-actions/amazon-ecs-deploy-task-definition/blob/v2.6.5/README.md), seen 2026-12-27). Turn on the deployment circuit breaker with rollback in the infra code ([ECS docs](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/deployment-circuit-breaker.html), seen 2026-12-27).
- ECS Express Mode (the AWS answer to "PaaS"): the action creates or updates the service and waits for it to be stable; needs an execution role and an infrastructure role ([README](https://github.com/aws-actions/amazon-ecs-deploy-express-service/blob/v1.3.0/README.md); [App Runner availability change](https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html), seen 2026-12-27).
- EC2 + Docker + Caddy: `aws ssm send-command --document-name AWS-RunShellScript --targets Key=tag:<k>,Values=<v> --parameters commands=[...]` ([CLI reference](https://docs.aws.amazon.com/cli/latest/reference/ssm/send-command.html), seen 2026-12-27); the instance profile needs the SSM managed-instance policy, and the instance pulls from ECR with its own role.
- Cloud Run: `deploy-cloudrun` takes `service`, `image`, `flags`; traffic is moved with `revision_traffic`/`tag_traffic` ([README](https://github.com/google-github-actions/deploy-cloudrun/blob/v3.0.1/README.md), seen 2026-12-27). Rollback: `gcloud run services update-traffic SERVICE --to-revisions=REV=100` ([gcloud reference](https://cloud.google.com/sdk/gcloud/reference/run/services/update-traffic), seen 2026-12-27).
- Azure Container Apps: `container-apps-deploy-action` has only floating major tags (`v2`, 2023); `az containerapp update --image` and `az containerapp revision activate` do the same with the pinned `azure/login` ([Azure CLI reference](https://learn.microsoft.com/en-us/cli/azure/containerapp), seen 2026-12-27).

### N6 migrations and backups, N8 rollback

- RDS: `aws rds create-db-snapshot --db-instance-identifier <db> --db-snapshot-identifier pre-deploy-<sha>-<run_id>`, then `aws rds wait db-snapshot-available --db-snapshot-identifier ...`; the waiter polls every 30 s and gives up (exit 255) after 60 checks, i.e. 30 min ([CLI reference](https://docs.aws.amazon.com/cli/latest/reference/rds/wait/db-snapshot-available.html), seen 2026-12-27).
- Migrations run with the **new** image as a one-off before traffic moves: ECS `aws ecs run-task` with a command override, `aws ecs wait tasks-stopped`, then fail the job unless the container exit code is 0; EC2 via SSM `docker compose run --rm app <migrate>`; Cloud Run as a job (`gcloud run jobs execute --wait`); ACA as a job. Exact command per pack comes from the pack (Django `manage.py migrate`, Rails `db:migrate`, ...).
- AWS Well-Architected OPS06-BP01: have a documented, tested rollback or fix-forward plan before every production change; keep changes small; use monitoring to decide fast ([OPS06-BP01](https://docs.aws.amazon.com/wellarchitected/latest/operational-excellence-pillar/ops_mit_deploy_risks_plan_for_unsucessful_changes.html), seen 2026-12-27).
- Rollback safety needs each version to work with the data and protocol of the version before it; Amazon uses a two-phase (prepare, then activate) deployment ([Builders' Library](https://aws.amazon.com/builders-library/ensuring-rollback-safety-during-deployments/), seen 2026-12-27). The database form is "expand, migrate, contract" ([Fowler, ParallelChange](https://martinfowler.com/bliki/ParallelChange.html), seen 2026-12-27): add columns/tables first, switch code, drop in a later release. With that rule, N8's "redeploy the previous image in one step" never runs a down-migration.
- Image tags must be immutable (git SHA; release tag as an extra tag) so "previous image" means one exact artifact ([ECR tag immutability](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-tag-mutability.html), seen 2026-12-27).

### N3 Claude review

- Inputs at v1.0.298 include `anthropic_api_key`, `claude_code_oauth_token`, the OIDC federation inputs, `prompt`, `claude_args`, `use_sticky_comment`, `track_progress`, `allow_fork_prs`, `restrict_untrusted_prs`, `plugins` ([action.yml](https://github.com/anthropics/claude-code-action/blob/v1.0.298/action.yml), seen 2026-12-27).
- Secret: `ANTHROPIC_API_KEY`, or `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token` (Pro/Max). A third way, workload identity federation from GitHub OIDC to an Anthropic service account, needs no secret at all ([setup.md](https://github.com/anthropics/claude-code-action/blob/v1.0.298/docs/setup.md), seen 2026-12-27).
- Permissions in the official auto-review example: `contents: read`, `pull-requests: write`, `id-token: write` (OIDC to the Claude GitHub App); trigger `pull_request` `[opened, synchronize]`; tools limited with `--allowedTools "mcp__github_inline_comment__create_inline_comment,Bash(gh pr comment:*),Bash(gh pr diff:*),Bash(gh pr view:*)"` ([solutions.md](https://github.com/anthropics/claude-code-action/blob/v1.0.298/docs/solutions.md); [faq.md](https://github.com/anthropics/claude-code-action/blob/v1.0.298/docs/faq.md), seen 2026-12-27).
- Safety: only actors with write access trigger it; bots blocked unless `allowed_bots`; fork PRs are skipped by default and the step then **succeeds without a review**, so a required check that only runs the action passes; `pull_request_target`/`workflow_run` carry base secrets and must not check out the PR head into the workspace root; on PRs from authors without write access, commands that run repo code are denied ([security.md](https://github.com/anthropics/claude-code-action/blob/v1.0.298/docs/security.md), seen 2026-12-27).
- Cost knobs: `claude_args: --max-turns N --model <id>`; the job's `timeout-minutes`; skip drafts; `concurrency` with cancel-in-progress so a push cancels the review of the previous commit ([usage.md](https://github.com/anthropics/claude-code-action/blob/v1.0.298/docs/usage.md), seen 2026-12-27). The Anthropic usage is billed to the key's account; Actions minutes to the repo.

### K1 runbooks

- Well-Architected OPS07-BP03: a runbook states the desired outcome, tools, special permissions, error handling and escalation, owner and last update, sits in version control, and is tried by someone other than its author; its template has a Runbook Info table (ID, description, tools, permissions, author, last updated, escalation) and numbered Steps ([OPS07-BP03](https://docs.aws.amazon.com/wellarchitected/latest/operational-excellence-pillar/ops_ready_to_support_use_runbooks.html), seen 2026-12-27; the pillar page says the guidance now lives in the Framework whitepaper).
- Google SRE: automated, reproducible (hermetic) releases with enforced policy ([SRE book ch. 8](https://sre.google/sre-book/release-engineering/), seen 2026-12-27); canary and roll back on signal ([SRE workbook, Canarying Releases](https://sre.google/workbook/canarying-releases/), seen 2026-12-27); incident roles and "stop the damage first" ([SRE book, Managing Incidents](https://sre.google/sre-book/managing-incidents/), seen 2026-12-27), already reflected in our incident runbook.

## Not verified

- No generated workflow has run yet; the first staging deploy of a trial project checks it. In particular `persist-credentials: false` on checkout together with claude-code-action (the action uses its own app token, so it should not matter).
- GCP Docker login via `token_format: access_token` + `docker/login-action` (user `oauth2accesstoken`) vs `gcloud auth configure-docker`: both documented patterns, not run.
- `gcloud run jobs execute --wait`, `az containerapp job start`, Cloud SQL `gcloud sql backups create` and Azure Postgres on-demand backup: commands not opened in their reference pages this session.
- ECS native blue/green (N8 "Blue / green") and canary on each cloud: not researched; this note implements only N8's default.
- The RDS manual-snapshot quota per region and snapshot cost: not checked; the job should prune its own `pre-deploy-*` snapshots beyond the last N.
- How the generator creates GitHub environments (`gh api -X PUT repos/{owner}/{repo}/environments/{name}`) and tag rulesets during repo creation: API not tried.
- The exact OIDC `sub` with owner and repo IDs has to be read at repo creation (`gh api repos/{owner}/{repo} --jq .id`); untested how the infra repo receives it.
- App Service deploy (Azure PaaS) and DigitalOcean / On-prem deploy steps.
- Unleash's licence change to AGPL-3.0: seen only in the GitHub API licence field, not in a release note.

## Recommendation

**Workflows to generate when N1 = GitHub Actions** (all actions pinned to the SHAs in the table above, `persist-credentials: false`, top-level `permissions: contents: read`, per-job additions only):

1. **`.github/workflows/deploy.yml`** (F11 builds images; skip for Vercel/Netlify). A reusable workflow (`on: workflow_call` with input `environment`, plus `workflow_dispatch` with a `choice` of the F4 environments):
   - `build` job: checkout, OIDC login (`configure-aws-credentials` with `role-to-assume: ${{ vars.DEPLOY_ROLE_ARN }}`; GCP `auth`; Azure `login`), registry login, `setup-buildx`, `build-push` tagged with `${{ github.sha }}` (plus the release version on prod), `cache-from/to: type=gha`. Output the image URI. Needs `id-token: write`.
   - `migrate` job (only if D3 is set), `environment: <env>`: N6 "Run automatically before deploy, after a backup" → backup step (RDS snapshot `pre-deploy-<sha>-<run_id>` + `rds wait db-snapshot-available`; self-hosted Postgres on the VM → `pg_dump -Fc` over SSM to S3), then the pack's migrate command as a one-off with the new image (ECS `run-task` + `wait tasks-stopped` + exit-code check; SSM `docker compose run --rm`). N6 "Manual approval step" → the same job in a separate `<env>-migrations` environment; on a private repo without required reviewers, it runs only from `workflow_dispatch`.
   - `deploy` job, `environment: <env>`, `needs: [build, migrate]`: per F3 as in the table (ECS render + deploy with stability wait; ECS Express action; SSM `docker compose pull && up -d` behind Caddy; `deploy-cloudrun`; `az containerapp update`). Kubernetes / Serverless / App Service write the "set this up" step.
   - `smoke` step: `curl --retry 10 --retry-all-errors -fsS "$APP_URL/health/"` (the pack's health path).
   - `concurrency: deploy-<env>` without cancel-in-progress, so two deploys never interleave.
2. **Callers per N4:**
   - "Merge to main deploys staging; release tag deploys prod" (default): `deploy-staging` job in the push-to-main workflow calls `deploy.yml` with `staging`; the release-please workflow (N7) calls `deploy.yml` with `production` when `steps.release.outputs.release_created` (because a `GITHUB_TOKEN` tag never triggers `on: push: tags`). If N7 = None, `on: push: tags: ['v*']` calls it.
   - "Merge to main deploys prod": push to main calls it with `production`.
   - "Manual deploy from the pipeline": `workflow_dispatch` only.
   - Environments `staging` and `production` (from F4). Production: deployment tags `v*` only and required reviewers where the plan allows (public repo, or Enterprise); otherwise a tag ruleset limiting who may create `v*` tags. The README says which applies.
3. **`.github/workflows/rollback.yml`** (N8 default): `workflow_dispatch` with `environment` and `image_tag` (default: the image of the last successful deploy, read from the deployment history). One job: re-point the service to that image (ECS: render + deploy the previous image; Express: same action with the old image; EC2: SSM sets `IMAGE_TAG` and `docker compose up -d`; Cloud Run: `update-traffic --to-revisions=<rev>=100`; ACA: `az containerapp update --image`), then the smoke check. **No migration step**: expand/contract makes the previous image safe on the current schema. Add the rule "a release never removes or renames what the previous release reads; drop in a later release" to CLAUDE.md and the db-reviewer agent. N8 "Blue / green" and "Canary": "set this up" step until researched.
4. **`.github/workflows/claude-review.yml`** (N3 = "Both: ..." or "Claude code review on every PR"): `on: pull_request: types [opened, synchronize, ready_for_review, reopened]`; `if: github.event.pull_request.draft == false`; `concurrency: claude-review-${{ github.event.pull_request.number }}`, cancel-in-progress; job `permissions: contents: read, pull-requests: write, id-token: write`; `timeout-minutes: 20`; checkout (`fetch-depth: 1`, `persist-credentials: false`); `anthropics/claude-code-action@bbf0250c9672175517039bce8e01e0ec1dfc7b23 # v1.0.298` with `anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}` (README names `CLAUDE_CODE_OAUTH_TOKEN` as the alternative), `use_sticky_comment: true`, a prompt that points at CLAUDE.md and `docs/stack-conventions.md` and asks for inline comments on real problems only, and `claude_args: --max-turns 15 --allowedTools "mcp__github_inline_comment__create_inline_comment,Bash(gh pr comment:*),Bash(gh pr diff:*),Bash(gh pr view:*)"`. Never `pull_request_target`; leave `allow_fork_prs` off; do not make this a required status check (forks pass it without a review). The setup step in the README: install the Claude GitHub App (`/install-github-app`) and add the secret.
5. **`docs/runbooks/deploy.md.tmpl` and `docs/runbooks/rollback.md.tmpl`** (K1 includes Runbooks), next to `incident.md.tmpl`, each with the OPS07-BP03 header (purpose and desired outcome, tools, permissions and who holds them, owner, last tried, escalation):
   - Deploy: before (CI green, migration reviewed for expand/contract, release notes, on-call free), steps (how each N4 path starts, what the jobs do, where the backup lands), verify (smoke URL, error rate and latency in F8 for 15 min), if it fails (go to rollback; when to fix forward instead), after (tag, release notes, STATE.md).
   - Rollback: when to roll back (decision rule and who decides), the one command (`gh workflow run rollback.yml -f environment=production -f image_tag=<tag>`), verify, data (no down-migrations; restore from the `pre-deploy-*` snapshot only for data loss, with its steps), tell users, open a postmortem.
6. **N9 "Simple flag table in our own DB"**: per pack, one migration for a `feature_flags` table (`key` primary key, `enabled` boolean, `description`, `updated_at`) and a helper `is_enabled(key, default=False)` read through a short cache, plus an admin toggle where the framework has an admin (Django admin). Use the mature library where the pack's framework has one (django-waffle 6.0.0, BSD-3-Clause; Flipper 1.5.1, MIT) and the plain table elsewhere; keep the helper's name and shape close to OpenFeature's `getBooleanValue(key, default)` so a later move to flagd (Apache-2.0) or Unleash is a provider swap. Unleash, LaunchDarkly, PostHog: write the SDK dependency and a TODO, no server.

**Runner-ups and why they lost:** GHCR as the one registry for all clouds lost on the extra long-lived pull secret for ECS. SSH deploys to EC2 lost to SSM on needing an inbound port and a private key in GitHub (SSH stays for non-AWS VMs). App Runner lost because AWS closed it to new customers. `on: push: tags` for prod lost because release-please's `GITHUB_TOKEN` tag never fires it. The `code-review` plugin in CI lost to a plain prompt on token cost per PR; it stays an opt-in.
