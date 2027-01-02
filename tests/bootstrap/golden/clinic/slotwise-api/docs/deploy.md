# Deploying SlotWise

How this repo reaches its environments, and what to set up once before the first deploy. The day-to-day steps are in
`docs/runbooks/deploy.md` and `docs/runbooks/rollback.md`.

## How a change reaches production

Deploy flow (N4): Merge to main deploys staging; release tag deploys prod.

- A push to `main` that passes CI deploys to **staging** (`.github/workflows/deploy-main.yml`).
- Merging the release PR that release-please keeps open makes the release and deploys it to **production**
  (`.github/workflows/release.yml`). A tag made by release-please cannot start a workflow of its own, so the deploy is a
  job of the release workflow.
- Any environment, by hand: `gh workflow run deploy.yml -f environment=<environment> -f ref=<commit, branch or tag>`.
  Production starts only from the default branch's workflow (`--ref main`, the default): a rollback
  trusts only what such a run recorded.
- Rollback: `gh workflow run rollback.yml -f environment=<environment> -f image_tag=<commit SHA>`, never a down-migration.
- Production runs an image by its digest (`<image>@sha256:...`), never by a tag: each production deploy builds the
  images itself, from a commit on the default branch, deploys the digests that build pushed, and records them as the
  run's artifacts `image-production-<commit SHA>-<app>`. A production rollback puts back the digests recorded for the
  commit it is given, and refuses a commit with no record (artifacts are kept 90 days, or less if the repository's
  artifact retention setting is lower). A record counts only if the run that made it ran the default branch's own
  code. So an image pushed to the shared registry under a tag, by another environment's role, never reaches
  production. Production builds use no build cache, as any run can write the shared one. A rollback reaches back as
  far as the shorter of the artifact retention and the registry's last `image_count` images per app on AWS and GCP (30
  by default, in the infra repo). After upgrading to deploy by digest, deploy production once: older releases have no record.

Each deploy (`.github/workflows/deploy.yml`) builds every app's image once, tagged with the commit SHA (in production
`<commit SHA>-production-<run>-<attempt>`, and deployed by its digest)
(Amazon ECR), backs up the database and runs the migration in the new image (N6: Run automatically before deploy, after a backup),
deploys it to ECS Fargate and waits until the service is stable,
then calls `/readyz` on the environment's URL. A deploy that fails its smoke check stays red: roll back.
Two deploys to one environment never run at once.
The images are built on GitHub's `ubuntu-24.04-arm` runner, for the ARM (Graviton) servers. In a private repository its
minutes are billed against the plan's GitHub Actions minutes (GitHub's Actions pricing page has the rates).

## Before the first deploy

Until the variables below are set, every deploy job is skipped and stays green, so a new repo's first push passes.
Tick these off once, in order. Write who did each in `STATE.md`.

- [ ] **Cloud account** (AWS): an account for this project, with separate accounts for staging and production where you can, and a budget alert.
- [ ] **Infra state** (Terraform): the state is kept remotely (a versioned, encrypted bucket with locking) before the first apply.
- [ ] **What the infra creates**, with these names (the workflows use them):
  - an ECR repository per app, `slotwise-<app>`, with **immutable tags**: <app> is each `app` in the list below;
  - an ECS cluster and, per app, a Fargate service `slotwise-<app>` whose task definition has a container named
    `<app>`, with the deployment circuit breaker and its rollback turned on;
  - the PostgreSQL database on RDS (its instance identifier is `DB_INSTANCE_ID`);
  - the apps: `[{"app": "backend", "context": ".", "port": 8000, "health_path": "/healthz", "smoke_path": "/readyz", "url_var": "APP_URL"}]`.
- [ ] **Deploy identity, no keys in GitHub** (OIDC):
  an IAM role per environment trusted by `token.actions.githubusercontent.com` with audience `sts.amazonaws.com`, allowed
  to push to the ECR repositories, update the ECS services, register task definitions, run tasks and pass their roles, and create RDS snapshots.
  Scope the trust to the environment. A repo created after 2026-07-15 has IDs in its token's subject:
  `repo:<owner>@<owner id>/<repo>@<repo id>:environment:<environment>`. Read the IDs with
  `gh api repos/<owner>/<repo> --jq '.owner.id, .id'`.
- [ ] **GitHub environments**: `staging`, `production`
  (`gh api -X PUT repos/<owner>/<repo>/environments/production`). On GitHub Free, Pro or Team, required reviewers
  and wait timers work only in public repos; branch and tag rules and environment variables need Pro or Team for a
  private repo. Where production cannot have reviewers, limit who may run deploys and push `v*` tags instead.
- [ ] **Production runs only from the default branch**: in the `production` environment, set **Deployment branches
  and tags** to the default branch and `v*` tags (Settings, Environments, production). This rule is
  the guard. The branch checks in `deploy.yml` and `rollback.yml` stop mistakes, but whoever pushes a branch can edit
  them, and the production role trusts the environment, not the workflow file. In the same environment, set the key
  that signs production's rollback records: `openssl rand -hex 32 | gh secret set IMAGE_RECORD_KEY --env production`.
  Set it only in the production environment, never as a repository or organization secret: those reach every job.
  Environment secrets and branch rules need a public repository, or a private one on GitHub Pro, Team or Enterprise;
  on GitHub Free a private repository has neither, so this guard does nothing there.
  Only a run this rule admits gets the key, so a rollback accepts only a record production's own build made. A
  production deploy without the key fails. Changing the key makes older records unusable: roll back to such a
  commit by deploying it again.
- [ ] **Release PRs**: Settings, Actions, General: allow GitHub Actions to create pull requests (release-please opens
  one). CI does not run on that PR by itself (a `GITHUB_TOKEN` PR starts no workflow); close and reopen it to run CI.
- [ ] **Variables** (Settings, Secrets and variables, Actions, Variables). None is a secret: there are no cloud keys.
  Environment variables need GitHub Pro or Team on a private repo; without them, set the same names on the repository.

| Variable | Where | What |
|---|---|---|
| `AWS_REGION` | repository | The AWS region. Setting it turns deploys on |
| `AWS_ROLE_ARN` | each environment | The role the deploy assumes |
| `ECS_CLUSTER` | each environment | The ECS cluster name |
| `DB_INSTANCE_ID` | each environment | The RDS instance to snapshot before each migration |
| `APP_URL` | each environment | The environment's https:// address; the smoke check calls it |

- [ ] **Domain and TLS**: a DNS name per environment pointing at the service's load balancer or URL, the same as `APP_URL`.
- [ ] **Secrets the app reads at run time** (database URL, keys): in the cloud's secret store, given to the app by the
  infra, never in GitHub or in the image.
- [ ] **First run**: `gh workflow run deploy.yml -f environment=staging`, then watch it with `gh run watch`.
