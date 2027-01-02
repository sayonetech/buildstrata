# How should production rollback prove a recorded digest came from the default branch's own deploy?

Date: 2026-12-31   Needs: (1) a record no branch or PR run can forge: only the default branch's deploy workflow or a release-tag run can make one the rollback accepts; (2) every deploy target (AWS ECS/ECS Express/EC2 with ECR, Cloud Run with Artifact Registry, Container Apps with ACR) on GitHub-hosted runners; (3) no paid service, open source or GitHub-native, checked in bash with gh/jq (or a pinned action); (4) a small change, working for public and private repos on the plans generated projects use (Free, Pro, Team); (5) keeps ADR 0048: production runs only a digest its own production build recorded.

The attack (from the PR #182 review): someone with write access puts a harmful `deploy.yml` in an early commit of a PR, pushes the branch, and the branch's own run uploads `image-production-<sha>-<app>` with a fake digest, from a job with **no** `environment:`. The PR is then merged with a merge commit or a rebase merge, so the commit lands in the default branch's history. Today `images.sh recorded` checks the record's run (event, path, head_sha an ancestor of the default branch), and that run passes every check. Note: the template now checks ancestry with local `git merge-base --is-ancestor` against a full clone; the earlier version used the compare API. The weakness is the same.

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| **a. GitHub artifact attestations** (`actions/attest` in the production build; `gh attestation verify` in rollback) | The signing certificate is filled in from the job's OIDC token and cannot be changed by the workflow. For a reusable workflow, the signer is that workflow (`deploy.yml@<ref>`), so `--cert-identity-regex '^https://github\.com/O/R/\.github/workflows/deploy\.yml@refs/(heads/main\|tags/v[^/]+)$'` accepts only main's or a v-tag's run ([gh attestation verify](https://cli.github.com/manual/gh_attestation_verify)). Needs `id-token: write`, `attestations: write` (and `artifact-metadata: write` for storage records) ([actions/attest](https://github.com/actions/attest)). **Private and internal repos need GitHub Enterprise Cloud. On Free, Pro and Team, attestations work only in public repos** ([docs](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations); [attest-build-provenance README](https://github.com/actions/attest-build-provenance)). | MIT (actions/attest); gh CLI MIT | Yes: actions/attest v4.2.2 (2026-08-04), pushed 2026-12-29; gh v2.108.0 (2026-12-16) |
| **b. A deployment to the protected `production` environment** (Deployments API) | Any token with `deployments: write` can create a deployment and statuses for any environment name. The REST docs list no check of the environment's branch rules for deployments made through the API ([Deployments REST](https://docs.github.com/en/rest/deployments/deployments)), and ADR 0048 already turned this down for that reason. The deployment GitHub creates on its own for an `environment:` job holds the workflow's sha and ref, not the image digest. | GitHub-native | n/a |
| **c. A record only the production cloud identity can write** (AWS SSM parameter, a GCP production-project resource, Azure's production ACR) | Every cloud's production deploy identity trusts only `repo:<owner>@<id>/<repo>@<id>:environment:production` (paths below), so it is exactly as strong as (f). But it needs new infra in three clouds, and on AWS the staging *apply* role has `ssm:*` on `*` (`templates/infra/aws/bootstrap/main.tf.tmpl:199`), so an SSM record would also need explicit denies. ECR and Artifact Registry repositories are shared by all environments, so a registry tag is out (ADR 0048). | Cloud-native | n/a |
| **d. First-parent history, plus the run's workflow/scripts equal to the default branch's** | A rebase merge puts the PR's early commits on first-parent, so the attack commit passes. Matching against the *current* `deploy.yml` breaks every rollback across a workflow edit, and matching against "some version that was on main" passes the attack commit, whose file was on main. It fails need 1. | n/a | n/a |
| **e. Keyless cosign on the public Sigstore instance** (`cosign sign-blob --bundle`, kept in the artifact) | Works on any plan, and the certificate identity binds the ref as in (a). But the public-good instance writes every signature to "an immutable transparency log that is publicly readable on the internet" ([GitHub: artifact attestations](https://docs.github.com/en/actions/concepts/security/artifact-attestations)). That would publish a private client repo's name, workflow path, refs and commit SHAs, which is why GitHub uses its own instance for private repos. | Apache-2.0 (sigstore/cosign) | Yes, pushed 2026-12-29 |
| **f. A record MAC keyed by a `production` environment secret** (HMAC-SHA256 with `openssl`; the key is an environment secret only `production` jobs receive) | "Secrets stored in an environment are only available to workflow jobs that reference the environment" ([Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)). A job naming the environment runs only if its deployment branch/tag rule matches the run's `GITHUB_REF` (same page). So a branch run gets neither the key nor the production role. A forged artifact has no valid MAC. Environment secrets and deployment branches work in private repos on Pro, Team and Enterprise, and in public repos on every plan ([Environments REST](https://docs.github.com/en/rest/deployments/environments); [Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)). | GitHub-native; openssl (Apache-2.0) on the runner | n/a |

## Findings

- Plan limit for attestations: "If you are on a GitHub Free, GitHub Pro, or GitHub Team plan, artifact attestations are only available for public repositories. To use artifact attestations in private or internal repositories, you must be on a GitHub Enterprise Cloud plan." ([docs.github.com](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations), seen 2026-12-31; the same text is in [actions/attest-build-provenance](https://github.com/actions/attest-build-provenance), seen 2026-12-31)
- Public repos sign with the Sigstore public-good instance: the bundle goes to a publicly readable transparency log. Private repos use GitHub's own instance, which has no transparency log ([docs.github.com](https://docs.github.com/en/actions/concepts/security/artifact-attestations), seen 2026-12-31)
- `gh attestation verify`: in the JSON output, "only the `signature.certificate` and the `verifiedTimestamps` properties contain values that cannot be manipulated by the workflow". The certificate is "populated directly from the OpenID Connect token". `statement.predicate` can be set by the workflow. "If your attestation was generated via a reusable workflow then that reusable workflow is the signer", checked with `--signer-workflow` or `--signer-repo`. Flags include `--cert-identity`, `--cert-identity-regex`, `--source-ref`, `--source-digest`, `--signer-digest`, `--predicate-type`, `--deny-self-hosted-runners`, `--bundle-from-oci`, `--format json`, `--jq`, `--limit` (default 30) ([cli.github.com manual](https://cli.github.com/manual/gh_attestation_verify), seen 2026-12-31)
- `--signer-workflow` takes a path (`[host/]<owner>/<repo>/<path>`) and `--source-ref` one exact ref. "Main or a v-tag" therefore needs `--cert-identity-regex` (same source, seen 2026-12-31)
- `actions/attest` permissions: `id-token: write`, `attestations: write`, `artifact-metadata: write`. With no predicate given it writes SLSA provenance; `predicate-type` plus `predicate`/`predicate-path` gives a custom predicate. For images use `subject-name` + `subject-digest` (+ `push-to-registry`) ([actions/attest](https://github.com/actions/attest), seen 2026-12-31). In SLSA provenance the commit is the *workflow's* `github.sha`, not the commit `deploy.yml` builds when started with `ref=<older commit>`. Binding the record to the built commit therefore needs a custom predicate, which is trustworthy only because the certificate proves main's workflow wrote it.
- Attestations REST: creating one needs write access to the repo; listing needs read access (`attestations: read` for fine-grained tokens) ([REST: attestations](https://docs.github.com/en/rest/repos/attestations), seen 2026-12-31). Write access lets anyone upload an attestation, so a user can store one; the certificate identity check is what rejects it.
- OIDC: a job that names an environment gets `sub` `repo:ORG/REPO:environment:NAME`; the token also carries `environment`, `ref`, `workflow_ref`, `job_workflow_ref` (for reusable workflows) and `runner_environment` ([OIDC reference](https://docs.github.com/en/actions/reference/security/oidc), seen 2026-12-31; matches docs/research/2026-12-27-deploy-and-review.md)
- Deployment branch and tag rules are "matched against the `GITHUB_REF` of the workflow run". Protection rules "require specific conditions to pass before a job referencing the environment can proceed". Name patterns are set "for branches or tags individually". Deployment branches and tags are in all public repos, and in private repos on Pro and Team. Required reviewers and wait timers in private repos need Enterprise ([Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments), seen 2026-12-31)
- "For access to environments, environment secrets, and deployment branches in private or internal repositories, you must use GitHub Pro, GitHub Team, or GitHub Enterprise." ([Environments REST](https://docs.github.com/en/rest/deployments/environments), seen 2026-12-31)
- "Get an environment" returns `deployment_branch_policy` (`protected_branches`, `custom_branch_policies`; null means no restriction). Anyone with read access can call it, and fine-grained tokens need Actions: read (same page, seen 2026-12-31). A workflow can therefore check that production *has* a branch rule.
- "Secrets stored in an environment are only available to workflow jobs that reference the environment." With required reviewers, a job gets them only after approval ([Deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments); [Secrets concepts](https://docs.github.com/en/actions/concepts/security/secrets), seen 2026-12-31)
- Reusable workflows: "To use an environment secret in a reusable workflow, set `environment` on the job in the reusable workflow." "If the caller workflow doesn't pass an environment secret, the secret resolves to an empty string in the reusable workflow. The workflow run doesn't show an error." `required: true` in `on.workflow_call.secrets` checks only that the caller passes it ([Reuse workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows), seen 2026-12-31). So `deploy-main.yml`, `release.yml` and `deploy-production.yml` must pass the secret by name, and `deploy.yml` must fail on an empty key itself.
- Deployments REST: creating a deployment needs Deployments: write, and `environment` is a free string (default `production`). The page says nothing about environment branch rules applying ([Deployments REST](https://docs.github.com/en/rest/deployments/deployments), seen 2026-12-31)
- actions/attest: MIT, not archived, last push 2026-12-29, latest release v4.2.2 (2026-08-04). sigstore/cosign: Apache-2.0, last push 2026-12-29. gh CLI latest v2.108.0 (2026-12-16) (GitHub API, seen 2026-12-31)

## What the generated projects configure today

- **AWS** (`templates/infra/aws/bootstrap/main.tf.tmpl:83-117, 451-560`): one IAM OIDC provider, `aud` = `sts.amazonaws.com`. The deploy role `<project>-deploy-<env>` trusts `sub` = `repo:<owner>@<owner id>/<repo>@<repo id>:environment:<env>` (plus `:environment:<env>-migrations` when listed). It can push to every app's shared ECR repo `<project>-<app>`, so staging's deploy role can push to the repos production deploys from (ADR 0048). Apply roles carry `ssm:*` (line 199). Everything is in one account (TODO: an account per environment).
- **GCP** (`templates/infra/gcp/bootstrap/main.tf.tmpl:93-156`): one workload identity pool. Its `attribute_condition` pins `repository_owner_id` and `repository_id`. Each deploy service account binds `principal://.../subject/repo:<owner>@<id>/<repo>@<id>:environment:<env>`. One shared Artifact Registry repo; each environment has its own project (`environment_projects`).
- **Azure** (`templates/infra/azure/bootstrap/main.tf.tmpl:1-33, 87-156`): federated credentials with the same `...:environment:<env>` subjects. The environments before production share one ACR. Production has its own ACR that only production's deploy identity can write, by `az acr import` by digest. The root README still says "TODO: the deploy workflow must deploy and promote by digest and import into this registry for production".
- No trust condition on any cloud checks `ref`, `job_workflow_ref` or the workflow path. Production's only guard is the `production` environment's rules.
- **Environment protection is a checklist item, not code**:
  - `templates/common/docs/deploy.md.tmpl:157-163` says to create the environments and to set **Deployment branches and tags** on `production` to the default branch (and `v*` tags with semantic releases). It calls that rule "the guard", and notes that on Free/Pro/Team private repos reviewers are unavailable and branch rules need Pro/Team.
  - `templates/infra/root/bootstrap/README.md.tmpl:24` says the same for the infra repo (`main` and `v*`).
  - Nothing generated checks that the rule exists.
- **Workflows**:
  - `deploy.yml` is reusable. `deploy-main.yml` (workflow_run/push on main) calls it, as do `release.yml` (push on main, release-please) and `deploy-production.yml` (push of `v*` tags). It can also be run by hand.
  - Production's `build` job runs in `environment: production` and uploads `image-production-<sha>-<app>` (90-day retention).
  - The `config` job refuses a production run whose ref or `github.sha` is not on the default branch.
  - `rollback.yml`: the `rollback` job runs in `environment: production` with `actions: read`. Its `config` job refuses unless `GITHUB_REF` is `refs/heads/<default>`.
- **The gap**: the artifact is uploaded from a job that has the production environment. Nothing stops a job *without* that environment, in any branch's run, from uploading an artifact of the same name. The record carries nothing that only a production job could make.

## Not verified

- That `secrets.<NAME>` of the `production` environment reaches `deploy.yml`'s jobs when the caller job passes `${{ secrets.<NAME> }}` by name and has no environment of its own. The docs say so, but the wording is thin and a 2021 runner issue (actions/runner#1490) reported otherwise. The first trial deploy must check it; the record step fails on an empty key, so a gap shows up loudly.
- That a *tag* named `main` cannot match a *branch* rule `main`. This is inferred from "name patterns must be configured for branches or tags individually" and from rules matching `GITHUB_REF`; the "Selected branches and tags" case is not tested.
- That REST-created deployments skip environment branch rules (option b). The docs do not say either way. It does not change the conclusion, since such a deployment carries no digest anyway.
- Whether `openssl dgst -mac HMAC -macopt hexkey:` is on `ubuntu-latest` (assumed: OpenSSL 3 is in the image). The key appears on that process's command line, visible to other processes on the same ephemeral runner during that step. A `python3 -c` HMAC that reads the key from the environment avoids that.
- On GitHub Free with a private repo there are no environment secrets and no deployment branch rules. Then no option except (a, which is not available there) or (e) protects the record. But on that plan any branch can already take the production role (its trust is only `environment:production`), so the rollback is no weaker than the deploy.
- Out of scope but related: today any write user can *deploy* (or roll back to) an intermediate commit of a rebase-merged PR, since only ancestry is checked. Option (f) makes the *record* trustworthy. It does not stop a reviewed-whole but never-reviewed-alone commit from being chosen. A squash-only merge rule, or `--first-parent` for the commit choice, would close that separately.
- The Fulcio certificate-transparency exposure in (e) is from memory; only the Rekor transparency log is cited above.

## Recommendation

**Option f: sign each production record with an HMAC keyed by a secret of the `production` environment, and have `images.sh recorded` accept only records whose MAC verifies.**

- **Deciding needs**:
  - (1) The key reaches only jobs admitted to `production`, the same deployment-branch rule (default branch + `v*` tags) that already guards the production cloud role. A branch run's artifact has no valid MAC.
  - (2) and (3) It is cloud-agnostic: bash plus `openssl`, no new action, no cloud resource, no paid service.
  - (4) It works wherever environment secrets and branch rules exist: public repos on every plan, private repos on Pro, Team and Enterprise. That covers the likely client setup, private repos on Team.
  - (5) A record still comes only from production's own build.
- **Runner-up, (a) attestations**: cryptographically stronger. The certificate binds `deploy.yml@refs/heads/main` directly, with no secret to manage and no reliance on the branch rule. It lost on need 4 alone: private repos on Free, Pro and Team cannot attest. If a project is public or on Enterprise Cloud, (a) could be added later as a second check.
- **Why the others lost**:
  - (c) gives the same trust as (f) but needs new infra and deny rules in three clouds.
  - (e) publishes private repos' metadata to a public log.
  - (b) and (d) do not stop the attack.

**Sketch of the change**:

1. **Setup** (`docs/deploy.md` checklist, next to "Production runs only from the default branch"): `openssl rand -hex 32 | gh secret set IMAGE_RECORD_KEY --env production`. The doc should say this secret is what proves a rollback record, and that its strength *is* the deployment-branch rule. Rotating the key makes older records unusable; the fallback is "deploy that commit again".
2. **`deploy.yml`**:
   - Declare `on.workflow_call.secrets.IMAGE_RECORD_KEY` (`required: false`, since staging-only callers don't need it).
   - In "Record the digest", add `env: IMAGE_RECORD_KEY: ${{ secrets.IMAGE_RECORD_KEY }}`, `COMMIT: ${{ needs.config.outputs.sha }}`, `ENVIRONMENT`.
   - When `ENVIRONMENT=production`: fail unless the key matches `^[0-9a-f]{64}$`, then write `$RUNNER_TEMP/image/$APP.mac` =
     `printf 'buildstrata-image-record/1\n%s\nproduction\n%s\n%s\n%s\n' "$GITHUB_REPOSITORY_ID" "$COMMIT" "$APP" "$DIGEST" | openssl dgst -sha256 -mac HMAC -macopt "hexkey:$IMAGE_RECORD_KEY" -r | cut -d' ' -f1`.
   - Upload both files in the same artifact (`path:` with two lines).
   - No new permission is needed.
3. **Callers**: in `deploy-main.yml`, `release.yml` and `deploy-production.yml`, add `secrets: { IMAGE_RECORD_KEY: ${{ secrets.IMAGE_RECORD_KEY }} }` to the `uses: ./.github/workflows/deploy.yml` job. Use that, not `secrets: inherit`, so no other secret is passed on.
4. **`rollback.yml`**: give the `rollback` job (already `environment: production`) `IMAGE_RECORD_KEY: ${{ secrets.IMAGE_RECORD_KEY }}` on the "images to put back" step.
5. **`images.sh recorded`**:
   - Require `IMAGE_RECORD_KEY` (64 hex) before any lookup.
   - Keep today's filters (not expired, same repo, deploy event and path, head_sha merged) as a cheap pre-filter.
   - For each candidate, newest first: download, `unzip -p` both `$app` and `$app.mac`, recompute the MAC over (repo id, `production`, `$COMMIT`, `$app`, digest), and compare.
   - On a mismatch or a missing `.mac`, emit `::warning title=Record refused::artifact <id> of run <run> has no valid production signature` and try the next one. The warning makes forged records visible.
   - With none valid, keep today's "Deploy that commit instead" error. `GITHUB_REPOSITORY_ID` is a default runner variable; the script also needs the digest checks it already does.
6. **Optional guard**:
   - In both `config` jobs (with `actions: read`), read `gh api repos/$GITHUB_REPOSITORY/environments/production --jq .deployment_branch_policy`.
   - If it is null, warn that production (and its rollback records) can be reached from any branch, and point to docs/deploy.md.
   - A warning, not an error: an error would block deploys on Free private repos. The coordinator should decide which.
7. **ADR**: amend ADR 0048 point 2/3 ("recorded where staging cannot write it") with a new ADR. The artifact is the index; the MAC keyed by a production-environment secret is the proof. Ancestry alone is not proof (the PR #182 finding). This research note goes in `docs/research/`.

**Tests** (in `tests/bootstrap/test_trial_deploy.py`):
- `ImagesScriptTest` with the fake `gh`/`git`:
  - a record with a valid MAC is accepted;
  - a record with no `.mac` (made before this change) is refused, and the error says to deploy the commit;
  - a newer record with a MAC under another key, or over another commit/app/digest, is skipped with the warning, and the older valid one is used;
  - an empty or malformed key fails before any `gh api` call;
  - a forged record passes every run filter, as in the attack (push event, `deploy.yml` path, merged head_sha), and is still refused.
- Render tests:
  - production's record step uses `secrets.IMAGE_RECORD_KEY` and fails on an empty value;
  - non-production records need no key;
  - all three callers pass the secret by name and none uses `secrets: inherit`;
  - `rollback.yml` passes the key to `images.sh recorded`;
  - `docs/deploy.md` has the `gh secret set IMAGE_RECORD_KEY --env production` step.
- The first real trial deploy (ADR 0048's list) checks that the environment secret reaches the reusable workflow through each caller.
