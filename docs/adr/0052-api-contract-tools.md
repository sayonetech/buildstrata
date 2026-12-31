# 0052: api-contract hands off with Prism, per-stack generators and oasdiff; the owner repo holds the contract

- Status: Accepted
- Date: 2026-12-31
- Issue: [#173](https://github.com/sayonetech/buildstrata/issues/173)
- Research: [2026-12-31-api-contract-tools](../research/2026-12-31-api-contract-tools.md)

## Context

`buildstrata:api-contract` runs workflow step 2c: a feature that adds or changes an API another repo or service
calls writes the contract change first, gets it approved, then hands consumers a package so backend, web and mobile
build in parallel (`docs/workflow.md`, rules 1 to 5). The package needs a mock server, typed clients, a
breaking-change check that honours D15, and a rule for where a contract shared across repos lives. The 2026-12-27
API foundation note already fixed the contract itself: each REST backend commits an OpenAPI 3.1 `openapi.yaml`.
Every tool had to run locally and in CI with no paid account or hosted service, under a permissive licence.

## Decision

1. **Mock server: Prism** (`@stoplight/prism-cli`, pinned), run from the approved `openapi.yaml`. Its install-time
   analytics are turned off (`SCARF_ANALYTICS=false`).
2. **Typed clients: one generator per consumer stack**, each pinned:
   - TypeScript (every web stack and React Native): **orval**, at 8.57.0 or later and kept current. It only ever
     reads the owner's approved, tagged contract, which is trusted input; its past advisories were all about
     untrusted specs reaching generated code.
   - Flutter: **swagger_parser**. Swift: **Swift OpenAPI Generator**. Kotlin: **openapi-generator** (`kotlin`).
3. **Breaking-change check: oasdiff** (`@oasdiff/oasdiff` on npm, or its Go binary; never the unscoped `oasdiff`
   npm name, which is a placeholder): `oasdiff breaking <last approved tag>:openapi.yaml openapi.yaml --fail-on
   MISSING-VERSION-BUMP --deprecation-days-stable=180`, the 180 days matching D15's six-month notice.
4. **The contract lives in its owner repo only.** Each approved version is a git tag there. Each consumer keeps a
   pinned copy at `contracts/<owner>/openapi.yaml` with a lock entry (repo, tag, commit, sha256), fetched by script;
   its CI checks the copy against the lock. Consumers never edit the copy; they ask the owner for a change.

The maintainer chose all four on 2026-12-31.

## Options considered

- **Mock:** Prism (chosen); Scalar's mock server (before 1.0, three mock-server advisories in 2026, one a critical
  remote code execution); Mockoon CLI (no OpenAPI 3.1); Microcks (heavier, 3.1 coverage unverified).
- **Clients:** the per-stack set (chosen); `@hey-api/openapi-ts` for TypeScript (still 0.x, no stable release since
  2026-06); openapi-generator for every stack (3.1 support in beta, needs a JDK on web and iOS machines);
  openapi-typescript (archived 2026-09, no more fixes).
- **Breaking change:** oasdiff (chosen); pb33f openapi-changes (before 1.0, no version-bump rule); OpenAPITools
  openapi-diff (OpenAPI 3.0 only); Optic (archived); `bump diff` (sends the specs to a hosted API by default).
- **Contract home:** owner repo with pinned copies (chosen); published packages (a registry and token per ecosystem);
  a separate contract repo (breaks the one-owner rule).

## Consequences

- `buildstrata:api-contract` runs these tools by their pinned commands and never reimplements them; its own script
  checks only the handoff (consumers named, a semver version higher than the last tag, its `CHANGELOG-api.md`
  entry) and the consumer's pinned copy against `contracts/lock.json`. The skill states the plan order.
- The TypeScript client named in the 2026-12-27 API foundation note (openapi-typescript) is replaced by orval for
  new work; no stack pack generated it yet.
- Each pack's `info.version` must be semver for oasdiff's version-bump rule; the packs are checked when api-contract
  first runs against them (listed under "Not verified" in the research note).
- Not verified, and watched: Prism on 3.1-only keywords, the generators on RFC 9457 error bodies, Kotlin on 3.1.
