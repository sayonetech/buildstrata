# Deploy runbook: SlotWise

| Runbook info | |
|---|---|
| Purpose and outcome | A release reaches an environment, migrated, and answers its smoke check; or it is stopped before users see a fault |
| Tools | GitHub Actions (`deploy.yml`, `rollback.yml`), the `gh` CLI, the AWS console, Sentry |
| Permissions | Write access to this repo to start a deploy; the `production` environment's reviewers or rules where the plan allows them (`docs/deploy.md`); no cloud keys: the workflow signs in with OIDC |
| Owner | The person who decides releases, and a backup: write their names here |
| Escalation | The incident lead in `incident.md`; the cloud provider's support for a platform fault |
| Last tried | Never: try it on staging, by someone other than its author, and write the date here |

## Before

1. CI is green on the commit you will ship, and the release-check skill (`.claude/skills/release-check/`) is done.
2. Each migration in the release only adds (expand). Nothing the running release reads is removed or renamed in this
   release; that comes in a later one (contract). Otherwise a rollback breaks.
3. The release notes say what changes for users.
4. Someone who can roll back is around for the next hour. Not on a Friday evening.

## Steps

1. Merge to `main`. When CI passes, **Deploy main** deploys to staging. Check the feature there.
2. Merge the release PR release-please keeps open. **Release** makes the release and deploys it to production.
3. Watch the run: `gh run watch`. The jobs are: build the images (tagged with the commit SHA), back up the database and migrate, deploy, smoke check. The run's summary lists each image's digest and tag and the RDS snapshot (`pre-deploy-<sha>-<run>`).
4. Write the commit SHA of this release and of the one before into the release notes: the one before is the rollback.

## Verify

1. The smoke check passed (`/readyz` on `APP_URL`).
2. Open the main flow yourself, as a user would.
3. For 15 minutes, watch the error rate and latency in Sentry against the hour before.

## If it fails

- **Build or migration failed**: nothing was deployed. Fix forward with a new commit. The snapshot stays; delete it once the fix is out.
- **Deploy or smoke check failed, or errors rose after it**: roll back now (`rollback.md`), then find the cause.
- **Data is wrong**: this is an incident (`incident.md`). Restoring a backup is the last resort, in `rollback.md`.

## After

1. Update `STATE.md` and the release notes.
2. Now and then, delete `pre-deploy-*` snapshots older than the last few releases (RDS keeps a limited number per region).
