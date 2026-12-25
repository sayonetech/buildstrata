# 0010. CI security scans and the E2E smoke test

Status: Accepted (decided by the maintainer on 2026-12-25)

Date: 2026-12-25

## Context

With the default N2, every generated repo had two CI steps that failed by default: "Dependency scan and SAST" in `ci.yml` and the E2E smoke in `e2e.yml` (#25). The pack format of ADR 0009 had no command for either, and which scanners G3 means had not been decided. Research: [docs/research/2026-12-25-ci-security-and-e2e.md](../research/2026-12-25-ci-security-and-e2e.md).

## Decision

1. **Dependency scan (every G3 option):** OSV-Scanner 2.8.1, as a plain CI step that downloads the release binary, checks its sha256 and runs `scan source --allow-no-lockfiles -r .`. A Go repo also runs `go run golang.org/x/vuln/cmd/govulncheck@v1.11.0 ./...` with the pack's Go version, because OSV-Scanner does not check the Go standard library.
2. **SAST (G3 "Dependency + SAST" and the options below it):** Semgrep CE 1.190.0, `uvx semgrep==1.190.0 scan --config p/default --error --metrics off`; a Rails repo also passes `--exclude` for `config/environments/development.rb` and `test.rb`, which Rails writes with detailed error pages on (right there; `production.rb` turns them off). The rules are fetched from the Semgrep registry at CI time and never copied into Buildstrata or the generated repo (Semgrep Rules License: internal use, no redistribution).
3. **Secret scan (G3 "+ secret scan" and below):** the existing `block-secrets.py` step.
4. **DAST on staging:** not generated at bootstrap; the README's "Not generated yet" names it.
5. **E2E smoke (N2 "E2E (Playwright) smoke"):** a web pack adds `@playwright/test@1.66.1` and writes `playwright.config.ts` (starts the production build) and `e2e/smoke.spec.ts` (home page answers 200 and shows a level-1 heading); Vitest excludes `e2e/**`. `e2e.yml` installs Chromium's headless shell each run, uncached.
6. **Pack format:** ADR 0009's `commands` gains one optional name, `e2e`. The scanners are the same for every toolchain, so packs get no security command.

## Options considered

- Dependency scan: native tools per toolchain (six tools and ignore formats, an experimental `uv audit`, an NVD key for Dependency-Check); Trivy (exits 0 on findings by default; a supply-chain compromise in March 2026).
- SAST: Opengrep 2.2.0 (runner-up: one binary and cross-file taint, but it relies on Semgrep serving its registry to another engine); CodeQL (not free for private repos); per-language tools (five tools, no Rust tool).
- E2E: `pnpm create playwright` (unpinned version, old workflow, all browsers).

## Consequences

- No CI step fails by default for a repo with a stack pack; a test keeps it so.
- The scan can fail later without any change to the repo, when a new advisory hits a pinned dependency or the pinned Go. That is the point of the scan; the fix is a version bump.
- Network at CI time: OSV's database, the Semgrep registry and Playwright's browser download.
- `p/default` is not pinned, so SAST findings can change between runs. Anonymous registry access has no guarantee; Opengrep or a pinned rules checkout is the fallback.
- One new optional pack command (`e2e`), a two-way change.
