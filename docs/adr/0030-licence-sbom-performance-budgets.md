# 0030: The licence check, SBOM and performance budgets use the pinned scanner, k6 and Lighthouse CI

- Status: Proposed
- Date: 2026-12-28
- Issue: #55
- Research: [docs/research/2026-12-27-licence-sbom-performance.md](../research/2026-12-27-licence-sbom-performance.md)
- Builds on: [0010](0010-ci-security-scans-and-e2e-smoke.md) (the scanner and its pin), [0026](0026-deploy-and-review-workflows.md) (deploy and release workflows)

## Context

G6 (licence check and SBOM) and H10 (performance budgets) are asked and saved, but the README only said they were not generated.

## Decision

1. **Licence check (G6 "Block..." or "Report only").** A `Licence check` job in `ci.yml`, for a repo with a stack pack, runs OSV-Scanner 2.8.1 (same download and checksum as the Security scan) with `--licenses`. A package whose licence is GPL or AGPL (not LGPL; `A OR B` only when every choice is) fails the job for "Block..." and is a warning for "Report only". Licences the scanner cannot name are listed in the job summary for a person to read. A scanner error fails the job.
2. **SBOM (G6 "Block... + SBOM").** When a release is made (N7 Semantic, `release.yml`), the same scanner writes a CycloneDX SBOM of every package (`--all-packages`) and attaches `sbom.cdx.json` to the release.
3. **JS bundle size (H10 first option).** A web pack names its client build folder (`bundle:` in `pack.yaml`). A `JS bundle size` job in `ci.yml` builds the app and fails when the gzipped JavaScript in that folder passes 300 KB, a starting point set in the job.
4. **API p95 and Lighthouse (H10).** When N4 deploys main to staging, `deploy-main.yml` gets a `performance` job after the deploy, on the staging environment: k6 2.4.0 (by checksum) runs `perf/api-p95.js` against `APP_URL` with a p95 under 500 ms (both H10 options); for a web repo, Lighthouse CI 0.18.0 checks the same `APP_URL` for a performance score of 90 or more (first option), median of three runs, reports kept in the run. A missing URL fails the job. Production is never load-tested.
5. What is not generated stays a TODO in the README: an apps repo, a repo whose deploy does not go to staging first, and the SBOM without a release workflow. A mobile repo has no release workflow, so it gets no SBOM.

## Options considered

- Syft for the SBOM: a second tool and pin for a file the scanner already writes.
- size-limit for the bundle: a dev dependency in every web pack's lockfile for one number.
- A CI job that starts the app for p95 and Lighthouse: needs a start recipe per stack and measures a CI runner, not an environment.
- An allowlist of licences: fails on MPL-2.0 and every "non-standard" licence, which G6 did not ask for.

## Consequences

- A GPL package that deps.dev calls "non-standard" is listed, not blocked.
- The 300 KB bundle limit counts every route's chunks; a team should lower it toward web.dev's 170 KB critical-path budget once it knows its pages.
- The performance job fails after a deploy has happened; it warns before a release, it does not stop the deploy.
- k6 is AGPL-3.0; it is downloaded and run as a tool, nothing of it is shipped.
