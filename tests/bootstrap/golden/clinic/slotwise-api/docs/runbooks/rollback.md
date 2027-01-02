# Rollback runbook: SlotWise

| Runbook info | |
|---|---|
| Purpose and outcome | The release before is running again within minutes of a bad release, with no data lost |
| Tools | GitHub Actions (`rollback.yml`), the `gh` CLI, the AWS console, Sentry |
| Permissions | Write access to this repo to run the workflow; the environment's reviewers where the plan has them. A database restore needs the cloud account's database admin |
| Owner | The person who decides rollbacks, and a backup: write their names here |
| Escalation | The incident lead in `incident.md`; the cloud provider's support for a platform fault |
| Last tried | Never: roll staging back once, by someone other than its author, and write the date here |

Rollback (N8): Redeploy the previous image in one step; migrations stay backward compatible (expand, then contract).

## When to roll back

Roll back when a release made things worse and the fix is not a one-line change you can ship in 15 minutes: the
smoke check failed, errors or latency rose after the deploy, or a main flow broke. The release owner or the incident
lead decides; when in doubt, roll back first and find the cause after.

## Steps

1. Find the commit of the release before: it is in the release notes, in the previous deploy run's summary, or
   `gh api "repos/<owner>/<repo>/deployments?environment=production&per_page=5" --jq '.[] | [.created_at, .sha] | @tsv'`
   (each deploy records the commit). In other environments the image tag is that commit SHA.
2. Run it:

   ```bash
   gh workflow run rollback.yml -f environment=production -f image_tag=<commit SHA>
   gh run watch
   ```

   On production it takes only a full 40-character commit SHA on the default branch, as a deploy does: a short SHA
   or a hotfix branch's commit is refused. It then puts back the image digests that commit's own production deploy
   recorded (the run's artifacts `image-production-<commit SHA>-<app>`), never an image found by its tag. A record
   counts only with production's signature, made with `IMAGE_RECORD_KEY`, a secret of the production environment
   (`docs/deploy.md`): the rollback needs that key too, and it skips any record without a valid signature, with a
   warning naming the artifact. With no signed record (the commit never reached production, its record is older than
   the artifact retention: 90 days, or the repository's setting if lower, the record was made before records were
   signed, or the key has been changed since) it refuses. It also refuses when the registry no longer holds the
   image: the infra repo keeps the last `image_count` images of each app on AWS and GCP (30 by default, every environment's builds
   counted; Azure keeps them all for now), so a
   rollback reaches back only as far as the shorter of the two. Releases from before deploy by digest, or from
   before records were signed, have no usable record: after upgrading, set the key and deploy production once before
   you need a rollback. When it refuses, deploy that commit
   instead, `gh workflow run deploy.yml -f environment=production -f ref=<commit SHA>`,
   which builds and records it again and runs its migration step. Elsewhere it takes an image tag. It checks the
   image is in the registry, puts it back on every app, and runs the smoke check. It runs no
   migration: migrations only add (expand, then contract), so the release before works on today's schema.
3. If GitHub Actions is down: in the ECS console, update each service to the task definition revision before.

## Verify

1. The workflow's smoke check passed.
2. Errors and latency in Sentry are back to where they were before the bad release.

## Data

- Never run a down-migration to roll back. A migration that broke the release before is a bug in that migration:
  ship a fix forward that adds back what was removed.
- Restore a backup only when data was lost or corrupted, and only as part of an incident: each deploy took an RDS
  snapshot named `pre-deploy-<sha>-<run>`. Restore it to a **new** instance (`aws rds restore-db-instance-from-db-snapshot`),
  compare, copy back what was lost, then switch over. Writes made since the snapshot are lost if you switch the app to it.

## After

1. Tell the people affected, in the channel the incident runbook names.
2. Mark the bad release in the release notes, and do not deploy it again.
3. Open a postmortem from `postmortem-template.md` within 5 working days.
