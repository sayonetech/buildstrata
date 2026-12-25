# Should generated Dockerfiles pin their base images by digest?
Date: 2026-12-25   Needs: a generated repo builds the same image twice (#30, Scorecard Pinned-Dependencies alerts #9-#11); security rebuilds of a base image still reach the repo without a person noticing; works on amd64 and arm64; works with each I12 option (Renovate, the default; Dependabot; Manual); no paid service. One researcher's notes were checked against the Renovate docs page on minimum release age; the digests were read with `docker buildx imagetools inspect`.

## Options

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| **Pin `tag@sha256:<index digest>` in the pack Dockerfiles, plus bot rules for digest updates** | Reproducible; clears Scorecard (it accepts `tag@digest`, and later stages named after a pinned stage). Renovate opens `digest` PRs for pinned lines, but `minimumReleaseAge` ages a digest by the tag's last push (Docker Hub) or holds it forever (registries with no timestamp, such as `gcr.io`), so the generated config needs a rule for digests | n/a: both bots run as hosted services; nothing is vendored | Yes |
| Keep tags; let Renovate pin on its first run (`docker:pinDigests`) | No digest to maintain in Buildstrata. Only Renovate users get pins; the first builds and the golden files stay unpinned; a `pinDigest` update is held by `minimumReleaseAge` the same way | n/a | Yes |
| Keep tags; dismiss the alerts | Patches arrive by themselves on rebuild, but two builds can get different images, with no audit trail (Docker build best practices) | n/a | n/a |

## Findings

Checked by hand (2026-12-25):

- The Renovate page [Minimum Release Age](https://docs.renovatebot.com/key-concepts/minimum-release-age/) (seen 2026-12-25) says that on Docker Hub, a digest update is aged by the tag's `tag_last_pushed`, so "re-pushing an existing tag restarts the delay". For registries with no release timestamps, "these digest updates are held indefinitely" under the default `minimumReleaseAgeBehaviour=timestamp-required`. It shows `{"digest": {"minimumReleaseAge": null}}` and a `packageRules` form for opting out.
- `docker buildx imagetools inspect` on every pack base image (`python:3.13-slim`, `python:3.12-slim`, `node:22-slim`, `nginx:1.30-alpine`, `ruby:3.3-slim`, `eclipse-temurin:25-jdk` and `-jre`, `golang:1.27.5-alpine`, `rust:1.100.1-slim`, `gcr.io/distroless/static-debian13:nonroot`, `gcr.io/distroless/cc-debian13:nonroot`): each is an OCI image index with both `linux/amd64` and `linux/arm64` entries, so one index digest serves both.
- Buildstrata's own `.github/dependabot.yml` covers GitHub Actions and the CI npm tools only.

From the research notes:

### 1. Renovate (dockerfile manager)

- With `tag@digest` in FROM, Renovate keeps the tag and opens PRs when the tag gets a new digest. Update type is `digest`. [docs/docker](https://docs.renovatebot.com/docker/) (seen 2026-12-25). Digest updates are added whenever `currentDigest` exists, so no preset is needed for already-pinned lines: [lookup/index.ts](https://github.com/renovatebot/renovate/blob/main/lib/workers/repository/process/lookup/index.ts) (seen 2026-12-25).
- Tag bumps write the new digest too (replace template `{{depName}}:{{newValue}}@{{newDigest}}`, digests resolved for all updates): [dockerfile/extract.ts](https://github.com/renovatebot/renovate/blob/main/lib/modules/manager/dockerfile/extract.ts), lookup/index.ts (seen 2026-12-25). The update type stays major/minor/patch.
- The generated packageRules match `patch` and `minor` only, so `digest` PRs are neither in those groups nor automerged. By default they get one branch per image+tag (`{{depName}}-{{currentValue}}`): [docker datasource](https://github.com/renovatebot/renovate/blob/main/lib/modules/datasource/docker/index.ts) (seen 2026-12-25). Automerge needs `default:automergeDigest` ([docs/docker](https://docs.renovatebot.com/docker/), [default.preset.ts](https://github.com/renovatebot/renovate/blob/main/lib/config/presets/internal/default.preset.ts), seen 2026-12-25) or a rule with `matchUpdateTypes: ["digest"]`.
- Inference: most of the listed tags (`python:3.13-slim`, `node:22-slim`, `nginx:1.30-alpine`, `golang:1.26-alpine`) carry no patch part, so their patch-level rebuilds arrive only as `digest` updates.
- `docker:pinDigests`: a packageRule setting `pinDigests: true` for the docker datasource (false again for argocd, devcontainer, helmv3, pyenv managers): [docker.preset.ts](https://github.com/renovatebot/renovate/blob/main/lib/config/presets/internal/docker.preset.ts), [presets-docker](https://docs.renovatebot.com/presets-docker/) (seen 2026-12-25). It is in `config:best-practices`, not `config:recommended`: [config.preset.ts](https://github.com/renovatebot/renovate/blob/main/lib/config/presets/internal/config.preset.ts) (seen 2026-12-25).

#### minimumReleaseAge and digests (the main trap)

Source: [minimum release age](https://docs.renovatebot.com/key-concepts/minimum-release-age/), [configuration options](https://docs.renovatebot.com/configuration-options/#minimumreleaseage), [lookup/digest.ts](https://github.com/renovatebot/renovate/blob/main/lib/workers/repository/process/lookup/digest.ts) (seen 2026-12-25).

- Renovate does not know when a digest was published. It ages a digest update against the timestamp of the newest version matching the current tag.
- Only Docker Hub gives timestamps for Docker images (`tag_last_pushed`). Re-pushing the tag restarts the delay. [docker datasource docs](https://docs.renovatebot.com/modules/datasource/docker/); open issue [#38659](https://github.com/renovatebot/renovate/issues/38659) (seen 2026-12-25).
- Default `minimumReleaseAgeBehaviour` is `timestamp-required` ([options source](https://github.com/renovatebot/renovate/blob/main/lib/config/options/index.ts)). GHCR, Quay, ECR and other non-Docker Hub registries, and unversioned tags, have no timestamp: their digest updates are "held indefinitely".
- Effect on our list (inference from the above):
  - `gcr.io/distroless/*:nonroot`: not Docker Hub and unversioned. Digest updates never raised.
  - Docker Hub tags: held for 14 days after each re-push. A tag re-pushed more often than every 14 days is never updated.
- Fix (untested): scope the age off for digests, e.g.
  ```json
  { "matchDatasources": ["docker"], "matchUpdateTypes": ["digest", "pinDigest"], "minimumReleaseAge": null }
  ```
  or a top-level `"digest": {"minimumReleaseAge": null}` (note this also affects GitHub Action digests). The docs show a `digest`-scoped override; the other option is `minimumReleaseAgeBehaviour: "timestamp-optional"` for registries without timestamps, which does not help a Docker Hub tag that is re-pushed often. Trade-off: the 14-day supply-chain delay no longer covers same-tag rebuilds.

### 2. Dependabot (`package-ecosystem: docker`)

- Reads and rewrites both tag and digest: [update_checker.rb `updated_requirements`](https://github.com/dependabot/dependabot-core/blob/main/docker/lib/dependabot/docker/update_checker.rb) (seen 2026-12-25). Docker's docs say it raises PRs for "base image tags and digests": [build best practices](https://docs.docker.com/build/building/best-practices/) (seen 2026-12-25).
- **Digest-only, same tag: not guaranteed.**
  - [PR #15103](https://github.com/dependabot/dependabot-core/pull/15103) (merged 2026-05-22, closes #15081) added experiment `docker_digest_only_update_suppression`: when on, a `tag@digest` line with a versioned tag gets no PR while the tag is unchanged. Unversioned tags and digest-only pins still update. Whether github.com has it on was not verifiable (seen 2026-12-25).
  - Separately, the current code skips a digest-only refresh when the index digest changed but no consumed platform did (`digest_refresh_is_noop?`). Same file (seen 2026-12-25).
  - Digest-only refreshes also wait for the cooldown window.
- Default cooldown of 3 days on version updates even without config; Docker supports `default-days` only, not semver-specific days: [options reference](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference) (seen 2026-12-25).
- Grouping: `groups` with `patterns`, `exclude-patterns`, `update-types` (major/minor/patch) is documented as a general option: same page. How a digest-only update maps to `update-types` is not documented; group by `patterns: ["*"]` to be safe (inference).
- Security updates: Docker is listed as version updates only (no security updates): [supported ecosystems](https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories) (seen 2026-12-25).
- Subdirectories: `directory` is one location; `directories` takes a list and supports globs and `*`: options reference. The docker fetcher reads files directly in each directory (not recursive) whose name matches `/dockerfile|containerfile/i`: [file_fetcher.rb](https://github.com/dependabot/dependabot-core/blob/main/docker/lib/dependabot/docker/file_fetcher.rb) (seen 2026-12-25). So each folder holding a Dockerfile must be listed or globbed, and `Dockerfile.tmpl` would be picked up.

### 3. Multi-arch

- Pin the image index (manifest list) digest. A multi-platform tag points to an index with its own digest; each platform manifest has a different digest ([DHI digests](https://docs.docker.com/dhi/core-concepts/digests/), seen 2026-12-25). Pulling an index lets Docker pick the variant for the host ([multi-platform](https://docs.docker.com/build/building/multi-platform/), seen 2026-12-25). Inference: a platform-manifest digest would force one architecture.
- Scorecard's docs say the same: pin by hash, or by manifest list hash for multi-architecture builds ([checks.md](https://github.com/ossf/scorecard/blob/main/docs/checks.md#pinned-dependencies), seen 2026-12-25).
- `docker buildx imagetools inspect image:tag` prints the index digest as the top-level `Digest:`, then per-platform digests under `Manifests:` ([reference](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/), seen 2026-12-25).
- A registry answers a tag request with the manifest type negotiated by `Accept`, with its digest in `Docker-Content-Digest` ([OCI distribution spec](https://github.com/opencontainers/distribution-spec/blob/main/spec.md), seen 2026-12-25). A client that does not accept index types can get a different digest.
- Renovate: resolves the tag's digest; if the current digest is a single-architecture one, it keeps that architecture's digest, otherwise the index digest ([docker datasource `_getDigest`](https://github.com/renovatebot/renovate/blob/main/lib/modules/datasource/docker/index.ts), seen 2026-12-25). So the initial pin must be the index digest.
- Dependabot: has index-aware comparison (above), so it works with index digests.
- Distroless tags are image indexes ([README](https://github.com/GoogleContainerTools/distroless/blob/main/README.md), seen 2026-12-25).

### 4. Scorecard Pinned-Dependencies, Dockerfile FROM

Source: [checks/raw/pinned_dependencies.go](https://github.com/ossf/scorecard/blob/main/checks/raw/pinned_dependencies.go) (seen 2026-12-25).

| FROM form | Result |
|---|---|
| `image:tag@sha256:<64 hex>` | pinned (regex `.*@sha256:([a-f\d]{64}|\${.*})`) |
| `image@sha256:<64 hex>` | pinned |
| `image:tag` | not pinned |
| `scratch` (also `scratch AS x`) | ignored |
| `FROM base` / `FROM base AS build`, where `base` is an earlier pinned stage | pinned |
| same, where `base` is unpinned | not pinned |
| `@sha256:${ARG}` | accepted as pinned |

- `${NAME}` ARG defaults are substituted before the check (only the braced form).
- Files checked: name matches `*Dockerfile*`, case-insensitive; vendor dirs and source-code/shell suffixes skipped.
- **Files with a `tmpl`, `template` or `tpl` name part are skipped** (`IsTemplateFile`, [listing.go](https://github.com/ossf/scorecard/blob/main/checks/fileparser/listing.go), seen 2026-12-25). So the generator's `Dockerfile.tmpl` files are not scored; the rendered `Dockerfile` in user repos is.
- The check covers other dependency types too, so digest pins alone do not guarantee full marks.

### 5. Docker docs and official images

- [Build best practices, "Pin base image versions"](https://docs.docker.com/build/building/best-practices/#pin-base-image-versions) (seen 2026-12-25): tags are mutable; a tag gets you newer patch versions on rebuild but no audit trail and possible breakage; a digest guarantees the same image. Quote: "you're opting out of automated security fixes, which is likely something you want to get." It recommends Dependabot to update tags and digests, and mentions Docker Scout's "No outdated base images" policy.
- [official-images README](https://github.com/docker-library/official-images/blob/master/README.md) (seen 2026-12-25): tenet "Actively rebuild for updates and security fixes"; multi-arch tags are OCI image indexes. The fetched summary found no guidance to consumers on digest pinning.

### 6. Distroless

The [README](https://github.com/GoogleContainerTools/distroless/blob/main/README.md) (seen 2026-12-25) gives **no guidance on pinning by digest** (no match for "digest" or "pin"). It says tags refer to image indexes, recommends verifying signatures with `cosign verify` (with the keyless identity and issuer the README gives), and advises naming the Debian version (`-debian13`).

### 7. Renovate and `Dockerfile.tmpl`

- The default dockerfile patterns are `/(^|/|\.)([Dd]ocker|[Cc]ontainer)file$/` and `/(^|/)([Dd]ocker|[Cc]ontainer)file[^/]*$/` ([manager source](https://github.com/renovatebot/renovate/blob/main/lib/modules/manager/dockerfile/index.ts), seen 2026-12-25). The second **already matches `Dockerfile.tmpl`**; no extra config is needed for literal FROM lines. It does not match `api.Dockerfile.tmpl`.
- Key name: `fileMatch` is now `managerFilePatterns` (regex written `/.../`, or glob); old config is migrated automatically ([options](https://docs.renovatebot.com/configuration-options/#managerfilepatterns), [migration](https://github.com/renovatebot/renovate/blob/main/lib/config/migrations/custom/file-match-migration.ts), seen 2026-12-25). User patterns are added to defaults, not replacing them.
- `ignorePaths` from `config:recommended` skips `tests/`, `test/`, `__tests__/`, `__fixtures__/`, `examples/` (default.preset.ts), so goldens and fixtures under `tests/` are ignored.
- `{{placeholder}}` in a tag: the dockerfile manager only treats `$` as a variable (extract.ts). Expect no usable update for those lines (not tested).
- A regex `customManagers` entry can update `image:tag@sha256` anywhere, e.g. in the data file holding versions. It needs `matchStrings` capturing `currentValue` and `currentDigest`, `datasourceTemplate: "docker"`, and an `autoReplaceStringTemplate` that writes `newDigest` if used ([regex manager](https://docs.renovatebot.com/modules/manager/regex/), seen 2026-12-25). Untested sketch:
  ```json
  { "customManagers": [ {
      "customType": "regex",
      "managerFilePatterns": ["/(^|/)Dockerfile\\.tmpl$/"],
      "matchStrings": ["FROM (?<depName>[^\\s:{]+):(?<currentValue>[\\w.-]+)@(?<currentDigest>sha256:[a-f0-9]{64})"],
      "datasourceTemplate": "docker",
      "autoReplaceStringTemplate": "FROM {{{depName}}}:{{{newValue}}}@{{{newDigest}}}"
  } ] }
  ```
  For literal lines this would duplicate the built-in manager, so use it only for places the built-in one cannot read.
- A placeholder tag plus a literal digest is unworkable: the digest depends on the tag value. Keep tag and digest together in the data that fills the placeholder (design inference).
- Repo observation, before this change: `stack-packs/*/files/Dockerfile.tmpl` used placeholders for java, go, ruby and rust versions; there is also a `python:3.12-slim` line. This repo's `.github/dependabot.yml` covers GitHub Actions and the CI npm tools only (checked by hand, above).

## Not verified

1. Whether GitHub's hosted Dependabot has `docker_digest_only_update_suppression` (or `docker_pin_digests`) enabled. Third-party repo reports conflict.
2. Whether Dependabot adds a digest to a tag-only line (code gates it on `docker_pin_digests`).
3. How often each listed Docker Hub tag is re-pushed, so how often the 14-day hold would starve it.
4. Any behaviour by test run: Renovate held-digest behaviour, the proposed rules, the custom manager, both bots on `{{placeholder}}` lines.
5. How Dependabot `groups.update-types` treats digest-only updates.
6. Official-images guidance to consumers on digest pinning: only a summarised fetch of the README was checked, not the docker-library FAQ.
7. Hosted versions of Renovate (Mend app) and Dependabot may lag or differ from `main`.
8. Whether every listed tag publishes both amd64 and arm64 was not checked tag by tag (distroless README lists both for static and cc).
9. The generated rule's `matchPackageNames` (`python`, `node`, ..., `gcr.io/distroless/**`): that Renovate's package name for a Docker Hub official image in a `FROM` line is the bare name, not `docker.io/library/python`. Not run against a real repo.

## Recommendation

**Pin every pack base image as `tag@sha256:<index digest>`, and make each I12 option keep the pins current.**

- **Renovate (default I12):** add one rule for Docker digest updates. It groups them, merges them once CI is green (like patch updates), and turns `minimumReleaseAge` off for them. Without this rule, `gcr.io` digests are held forever, and Docker Hub digests whose tag is re-pushed more often than every 14 days never come through.
- **Dependabot:** add a `docker` entry for the repo's Dockerfile, grouped weekly. Tag bumps update the digest. Same-tag digest refreshes may be suppressed by a Dependabot experiment (not verified), and the generated README says so.
- **Manual:** the README says the digests must be bumped by hand to get security rebuilds.
- **Buildstrata's own pins:** a script re-reads each pinned tag's index digest and rewrites the pins. It runs before each release, and the stack-packs smoke (which builds every image) tests the result. The Dockerfile templates get literal tags, so a pin can be read and checked. A test keeps each tag equal to the pack's toolchain version.

The deciding needs are reproducible builds and security rebuilds that still arrive. Docker's own guidance names this trade-off ("you're opting out of automated security fixes") and answers it with a bot. The runner-up, letting Renovate pin on its first run, leaves Dependabot and Manual users unpinned and keeps the alerts on the files users get.
