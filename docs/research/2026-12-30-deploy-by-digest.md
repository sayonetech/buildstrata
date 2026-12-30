# How does production deploy by image digest, and where is the digest recorded?

Date: 2026-12-30   Needs: production runs only an image that its own build of a default-branch commit produced, so an image another environment's role pushed (even under the same tag) can never reach it; every environment keeps one shared registry; a production rollback finds the image of an older commit without trusting a tag; works for every deploy target we generate (ECS, ECS Express Mode, EC2 + Compose over SSM, Cloud Run, Container Apps); no new long-lived secret.

Issue: [#160](https://github.com/sayonetech/buildstrata/issues/160). The maintainer chose "production deploys by digest" on 2026-12-30 (separate registries and "document the gap only" were not chosen); this note settles how. Amends point 8 of [ADR 0026](../adr/0026-deploy-and-review-workflows.md), see [ADR 0048](../adr/0048-production-deploys-by-digest.md).

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| A. Record the digest in a workflow artifact of the default-branch run that built it; rollback reads it through the REST API | `docker/build-push-action` outputs `digest`; artifacts are immutable and their API entry names the run's `head_branch` and repositories | MIT (actions) | yes |
| B. Record it in the registry (a second tag such as `production-<sha>`, or an OCI annotation) | Staging's role can push to the shared registry too, so a record there is as forgeable as the tag it replaces | - | - |
| C. Record it in a GitHub deployment's payload | Any workflow with `deployments: write` on any branch can create a deployment with any payload, so it is no better than B for this threat (not tested) | - | - |
| D. Job outputs only | Gone after the run: a later rollback cannot read them; a matrix job's outputs also overwrite each other | - | - |

## Findings

- `docker/build-push-action` has the outputs `imageid`, `digest` ("Image digest") and `metadata` ("Build result metadata") ([README](https://github.com/docker/build-push-action), seen 2026-12-30).
- ECR: with tag immutability on, pushing a tag that is already in the repository returns `ImageTagAlreadyExistsException`; immutability applies to every tag ([ECR user guide, tag mutability](https://docs.aws.amazon.com/AmazonECR/latest/userguide/image-tag-mutability.html), seen 2026-12-30). So production cannot push the commit-SHA tag staging pushed first: its own build needs a tag of its own (we use `<sha>-production-<run id>-<attempt>`).
- ECS: a container definition's `image` takes `repository-url/image:tag` or `repository-url/image@digest`, and ECR images by `registry/repository@digest`; by default ECS resolves a tag to a digest at deploy time (`versionConsistency`) ([ECS task definition parameters](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_definition_parameters.html), seen 2026-12-30). That resolution pins running tasks; it does not say which image the tag named when the deploy started, which is what #160 is about.
- Artifact Registry: an image is addressed as `IMAGE@IMAGE-DIGEST`; "each image digest is a unique identifier for an image version and cannot be changed"; with immutable tags "a tag always points to the same image digest" ([Artifact Registry, Docker image names](https://docs.cloud.google.com/artifact-registry/docs/docker/names), seen 2026-12-30).
- Cloud Run deploys an image by tag or by exact digest (`...my-image@sha256:...`); a tag is resolved to a digest and "the revision will always serve this particular digest" ([Cloud Run, deploying](https://docs.cloud.google.com/run/docs/deploying), seen 2026-12-30).
- ACR: "Address by digest: `[loginServerUrl]/[repository]@[sha256:digest]`"; pulling by digest "guarantees the image version you're pulling, even if you push an identically tagged image later" ([ACR concepts](https://learn.microsoft.com/en-us/azure/container-registry/container-registry-concepts), seen 2026-12-30).
- Docker Compose: `image` follows `[<registry>/][<project>/]<image>[:<tag>|@<digest>]`, with the example `redis@sha256:...` ([Compose container spec](https://docs.docker.com/reference/compose-file/container-spec/), seen 2026-12-30). So the EC2 server's Compose file can take one full image reference per app (`<APP>_IMAGE`) instead of a registry plus a tag.
- `actions/upload-artifact`: names are unique within a run, artifacts from v4 on are immutable, `retention-days` defaults to the repository setting with a maximum of 90 days unless the repository settings allow more, and the step outputs `artifact-id` and `artifact-digest` ([README](https://github.com/actions/upload-artifact), seen 2026-12-30). v7.0.2 is commit `cf430e030ddbb5b0abf93d22962f4752f3646cd9` (`git ls-remote`, 2026-12-30), as already pinned in this repo's scorecard workflow.
- `actions/download-artifact` downloads the current run's artifacts by `name` or glob `pattern`, with `merge-multiple` to put them in one folder ([README](https://github.com/actions/download-artifact), seen 2026-12-30). v8.0.2 is commit `9000827ccba6bdab643e8b6fd33ac0654aef8333` (`git ls-remote`, 2026-12-30).
- REST: `GET /repos/{owner}/{repo}/actions/artifacts?name=` lists artifacts by exact name; each has `expired`, `created_at` and `workflow_run` with `id`, `repository_id`, `head_repository_id`, `head_branch` and `head_sha`; `GET .../actions/artifacts/{id}/zip` downloads one ([REST, artifacts](https://docs.github.com/en/rest/actions/artifacts), seen 2026-12-30). Both need Actions read ([permissions for fine-grained tokens](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens), seen 2026-12-30).

## What this gives

- A production deploy always builds (no "already built" shortcut), pushes under a tag only it uses, takes the digest from `build-push-action`, deploys `<repository>@<digest>`, and uploads `image-production-<sha>-<app>` holding that digest. The run's `config` job already refuses a commit that is not on the default branch.
- A production rollback takes the commit SHA as before, looks up `image-production-<sha>-<app>` artifacts whose run was on the default branch of this repository (`head_branch`, `head_repository_id = repository_id`) and not expired, and deploys that digest. With none, it refuses. Only code merged to the default branch runs on that branch, so only reviewed code can make such a record; staging's cloud role cannot write one at all.
- Staging and QA deploy by digest too (one code path: the digest of the image the run built, or of the commit-SHA tag already in ECR); their rollback keeps taking a tag, because those environments may run any branch and the tag is immutable in ECR and Artifact Registry.

## Not verified

- Nothing here was run against a real cloud: `az containerapp update --image <acr>/<repo>@sha256:...` and the ECS Express Mode action's `image` input ("The container image URI to deploy", [README](https://github.com/aws-actions/amazon-ecs-deploy-express-service), seen 2026-12-30) do not say in their docs that they take a digest; both pass the reference to the platform, which the ACR and ECS pages above say accepts one. The first deploy of a trial project checks it.
- Whether the artifacts API lists an artifact of a run that is still in progress; the rollback only reads finished runs' artifacts, and a deploy reads its own run's with `download-artifact`.
- A record lasts as long as the artifact retention (90 days by default; a private repository can allow more) and as long as the registry keeps the image (the infra keeps the last 30 per repository). After that a rollback refuses, and the way back is a deploy of that commit, which builds and records it again.
- Option C (deployment payloads) was not tried; it was dropped on the permission argument above.

## Recommendation

Option A. It is the only record staging's role cannot write and a later run can read, it needs only the workflow's own `GITHUB_TOKEN`, and the digest it records comes straight from the build. Runner-up: B, which loses because the shared registry is exactly what staging can write.
