# 4. Contributions are signed off under the DCO, not a CLA

Status: Proposed

## Context
Buildstrata is Apache-2.0 and wants first-time contributors. We need a clear record that each contribution may be shared under the project license. Research: [docs/research/2026-12-24-github-release-ci-and-contribution-license.md](../research/2026-12-24-github-release-ci-and-contribution-license.md).

## Decision
Every commit carries `Signed-off-by` per the [Developer Certificate of Origin 1.1](../../DCO). A CI job (`pr-checks.yml` → DCO sign-off) blocks pull requests with unsigned commits; bot commits are exempt. Contributors keep their copyright and license contributions under Apache-2.0 (inbound = outbound).

## Options considered
- CLA: broader rights for the company (including relicensing) but more friction, a signature service to run, and a known source of contributor distrust.
- No mechanism: simplest, but no explicit per-commit record.

## Consequences
- Relicensing later would need every contributor's consent. Acceptable: Apache-2.0 is intended to stay.
- Contributors must use `git commit -s`; CONTRIBUTING explains how to fix a missing sign-off.
