# 0053: Production rollback records are signed with a production-only key

- Status: Accepted
- Date: 2026-12-31
- Decided by: the maintainer, 2026-12-31
- Amends: points 2 and 3 of [ADR 0048](0048-production-deploys-by-digest.md)
- Research: [How should production rollback prove a recorded digest came from the default branch's own deploy?](../research/2026-12-31-rollback-provenance.md)

## Context

ADR 0048 has production roll back only to a digest its own production build recorded, in an artifact named `image-production-<commit>-<app>`. `scripts/deploy/images.sh recorded` trusts such an artifact when its run was a deploy workflow's push, dispatch or follow-on run, from this repository, and its commit is in the default branch's history. The security review of PR #182 showed that this is not proof. Anyone who can push a branch can run a changed workflow that uploads an artifact with that name. If that commit later reaches the default branch, which happens when a pull request is merged with a merge commit or a rebase and keeps its early commits, the rollback accepts a digest no production build made. The run's branch name, its workflow path and the default branch's first-parent history cannot tell the two apart.

## Decision

1. **The record is signed.** When a production build records an app's digest, it also writes `<app>.mac`: HMAC-SHA256 over the lines `buildstrata-image-record/1`, the repository id, `production`, the commit, the app and the digest, keyed by `IMAGE_RECORD_KEY`. Both files go in the same artifact. The artifact stays the index, and the signature is the proof.
2. **Only production holds the key.** `IMAGE_RECORD_KEY` is a secret of the `production` environment (64 hex characters, from `openssl rand -hex 32`). An environment secret reaches only jobs admitted to that environment, and the environment's **Deployment branches and tags** rule (the default branch, and `v*` tags when N7 is Semantic) decides which runs are admitted. That is the same rule that already guards the production cloud roles, which trust `environment:production`. A branch run's job is not admitted, so it cannot sign.
3. **The callers pass it by name.** `deploy-main.yml`, `release.yml` and `deploy-production.yml` pass `IMAGE_RECORD_KEY` to `deploy.yml` by name, never with `secrets: inherit`. The build job sets the environment, so it receives the environment's value. A caller that passes nothing gives an empty string, so a production record step with no valid key fails the deploy.
4. **The rollback checks it.** `rollback.yml` gives the key to `images.sh recorded`. The script refuses to start without a valid key. It keeps the checks it already has as a cheap pre-filter (not expired, same repository, a deploy run, a commit on the default branch). Then, newest first, it accepts the first record whose signature matches. A record with no signature or a wrong one is skipped with a warning naming the artifact and run. With none valid, it refuses and says to deploy that commit again, as today.
5. **What it costs.** Records made before this change have no signature and are refused: their commits are deployed again to be rolled back to. Rotating the key makes every older record unusable in the same way. The key is only as strong as the environment's branch rule, so `docs/deploy.md` puts both in one checklist item.

## Options considered

| Option | Why not chosen |
|---|---|
| GitHub artifact attestations (`gh attestation verify --signer-workflow … --source-ref …`) | Stronger: the certificate names the workflow and the ref, with no key to manage. But on GitHub Free, Pro and Team, attestations work only in public repositories, and private repositories need Enterprise Cloud. Most generated projects are private. It can be added later as a second check. |
| A record written to each cloud by the production role | As strong, but it needs new resources and deny rules in three clouds. |
| Keyless signing with cosign | It publishes a private repository's name and refs to a public log. |
| The Deployments API, or first-parent history | Neither stops the attack: any branch can create a deployment, and a rebase merge puts the early commits on the first-parent line. |

## Consequences

- One more secret to set per project, in the production environment. `docs/deploy.md` gives the command, and the first trial deploy checks that it reaches the reusable workflow through each caller.
- **No protection without environments.** Environment secrets and branch rules exist on public repositories on every plan and on private repositories on Pro, Team and Enterprise. On a Free private repository the signature proves nothing, and `docs/deploy.md` says production needs one of those.
- **A flood can still refuse a rollback.** The rollback checks at most the newest 50 records whose commit is on the default branch. Records from unmerged branches are filtered out for free, so filling those 50 needs many forged records from commits that were merged, which takes someone with write access and a merged pull request. Each refused record is named in a warning, and the fallback, deploying that commit again, always works. This is accepted: a larger cap only moves the number.
- **The key is on `openssl`'s command line** in the record step and in the rollback. On a GitHub-hosted runner the job runs alone on a fresh machine, so only its own steps can see it. Production jobs must not run on shared self-hosted runners.
- Still open, and not fixed here: anyone who can start the production deploy or rollback can choose an early commit of a rebase-merged pull request, because only ancestry is checked for the commit chosen. Allowing only squash merges on the default branch closes that. It is a repository setting, recorded as a follow-up.
