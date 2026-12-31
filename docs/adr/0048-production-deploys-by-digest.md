# 0048: Production deploys by image digest

- Status: Accepted
- Date: 2026-12-30
- Issue: [#160](https://github.com/sayonetech/buildstrata/issues/160)
- Decided by: the maintainer, 2026-12-30
- Amends: point 8 of [ADR 0026](0026-deploy-and-review-workflows.md)
- Amended by: [ADR 0053](0053-signed-rollback-records.md) (points 2 and 3: production's rollback records are signed)
- Research: [How does production deploy by image digest, and where is the digest recorded?](../research/2026-12-30-deploy-by-digest.md)

## Context

ADR 0026 point 8 keeps one registry for every environment, so staging's role can push images that production could deploy. Production already deploys and rolls back only commits on the default branch, and ECR and Artifact Registry tags are immutable. One gap stayed open: staging's role could push an image under the SHA of a merged commit before production built it, and `deploy.yml` reused a tag that existed. Environments keep sharing one registry; separate registries and "document the gap only" were not chosen.

## Decision

1. **Production deploys the digest its own build produced.** In `deploy.yml` a production run always builds each app's image, from the commit its `config` job checked is on the default branch, and pushes it under a tag only that run uses (`<sha>-production-<run id>-<attempt>`, since the commit-SHA tag may exist and is immutable). The deploy step takes the `sha256` digest from `docker/build-push-action` and deploys `<repository>@<digest>`: ECS task definition, ECS Express Mode, the EC2 server's Compose file (one `<APP>_IMAGE` per app in `release.env`), Cloud Run and Container Apps. A tag never names what production runs.
2. **The digest is recorded where staging cannot write it**: each build uploads the artifact `image-<environment>-<commit sha>-<app>` holding the digest. An artifact is immutable, and the REST API names the branch and repository of the run that made it.
3. **Production rollback resolves a commit to its recorded digest.** `rollback.yml` still takes a full commit SHA on the default branch for production; it then looks up `image-production-<sha>-<app>` artifacts from deploy runs of this repository (started by a push, by hand or after CI, from one of the workflows that deploy; never a pull request's run, which executes its merge ref) whose own commit is on the default branch (its own history, checked out in full; not the run's branch name, which any branch or tag can take), that have not expired, and puts back that digest. So that such a run runs only merged code, `deploy.yml` takes its deploy scripts from its own commit, never from the ref it deploys, and production builds read no build cache (any run can write the shared one). With no record (never deployed to production, or the artifact expired) it refuses and says to deploy that commit instead, which builds and records it again.
4. **Staging and QA** deploy by digest too, for one code path (the digest of the image the run built, or of the commit-SHA tag already in ECR), and their rollback keeps taking an image tag: those environments may run any branch, and their tags are immutable in ECR and Artifact Registry.

## Options considered

- Record the digest in the registry (a second tag or an OCI annotation): staging's role can write it, so it closes nothing.
- A GitHub deployment's payload: any workflow with `deployments: write`, on any branch, can write one.
- Separate registries per environment, or only documenting the gap: not chosen by the maintainer.

## Consequences

- A production deploy builds its images again instead of promoting staging's; the build cache keeps it short. Production runs the same commit as staging, not the same bytes.
- The registry holds one more image per production release (the infra keeps the last 30 per repository).
- A production rollback works for as long as the artifact and the image are kept (artifact retention: 90 days by default). Older releases come back by deploying their commit again.
- Servers made by an older EC2 starter read `<APP>_TAG` and must be replaced (their user data changes) before the first deploy by digest.
- Not run against a real cloud yet; the research note lists what the first trial deploy checks.
