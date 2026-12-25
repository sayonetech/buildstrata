# 0011. Pin Dockerfile base images by digest

Status: Accepted (decided by the maintainer on 2026-12-25)

Date: 2026-12-25

## Context

Every stack pack's `Dockerfile.tmpl` pulls its base images by tag, such as `python:3.13-slim` or `gcr.io/distroless/static-debian13:nonroot`. A tag can point to a new image at any time, so two builds of one generated repo can get different base images. OpenSSF Scorecard (Pinned-Dependencies) flags these lines in the golden files, which are exact copies of what users get: alerts #9, #10 and #11 (#30). Pinning has a cost. Security rebuilds of a base image stop arriving by themselves, so a bot or a person has to move the pin. Research: [docs/research/2026-12-25-base-image-digests.md](../research/2026-12-25-base-image-digests.md).

## Decision

1. **Every pack base image is pinned as `tag@sha256:<digest>`.** The digest is the multi-platform image index digest, the top-level `Digest:` that `docker buildx imagetools inspect` prints, so one pin builds on amd64 and arm64. The tag stays in the line so that people and bots can read the version.
2. **Literal tags in the templates.** The `{{pack.<toolchain>_version}}` placeholders in `FROM` lines are replaced by the literal version, since a digest belongs to one tag. A test keeps each tag equal to the pack's `toolchain.floor`, and a test fails on any unpinned `FROM` line in a pack (a later stage named after an earlier one counts as pinned, as it does in Scorecard).
3. **The generated repo keeps the pins current, for each I12 option:**
   - *Renovate (the default):* one more `packageRules` entry for Docker `digest` updates of the Dockerfile base images the packs ship (the official Docker Hub images and distroless, by name; images a team adds keep Renovate's defaults). It groups them into one weekly PR, merges it once CI is green, and sets `minimumReleaseAge` to `null`. Renovate ages a digest by its tag's last push on Docker Hub, and holds it forever on registries that publish no timestamp (`gcr.io`), so with the 14-day age these updates would never arrive.
   - *Dependabot:* a `docker` entry for each folder with a Dockerfile, grouped weekly. Tag bumps move the digest too. Same-tag digest refreshes may be held back by a Dependabot experiment, so the generated README says so.
   - *Manual:* the generated README says the digests must be bumped by hand to get security rebuilds.
4. **Buildstrata refreshes its own pins with a script, before each release.** `scripts/pin-base-images.py` reads each pinned tag's current index digest and rewrites the pins. It runs as a step of `docs/maintainers/releasing.md`, and the stack-packs smoke (which builds every image) tests the change. This answers part of the roadmap's open question 4 for base images.

## Options considered

- **Pin, with bot rules for digests (chosen):** builds are reproducible, the Scorecard alerts close, and security rebuilds still arrive through the repo's bot.
- **Keep tags and let Renovate pin on its first run (`docker:pinDigests`):** Buildstrata has no digests to maintain. But Dependabot and Manual repos stay unpinned, the files users get still fail Scorecard, and `pinDigest` updates are held by `minimumReleaseAge` in the same way. This is the runner-up.
- **Keep tags and dismiss the alerts:** patches arrive on every rebuild, but builds are not reproducible and have no audit trail. Docker's own guidance is to pin and let a bot update the pin.

## Consequences

- A fresh project starts on the digests of Buildstrata's last release. Its bot moves them to current ones in the first week.
- With Renovate, base-image rebuilds merge without the 14-day wait that other updates have. CI, including the security job of ADR 0010, is what gates them.
- With Dependabot, same-tag rebuilds may not arrive (not verified). The README says so, and switching to Renovate fixes it.
- Version bumps in a pack, such as Go 1.27.5 to 1.27.6, now change the `FROM` line as well as `toolchain.floor`. The test catches a mismatch.
- Images in `docker-compose` files (databases, caches) are not covered here. Scorecard does not score them. A later change can pin them the same way.
