# What does a generated repo's CI run for G3's security checks and N2's E2E smoke?

Date: 2026-12-25   Needs: the checks are free in private repos, need no account, token or paid GitHub feature, run pinned on `ubuntu-latest`, cover all nine stack packs (six toolchains), follow G3's options, and pass on a fresh starter so no CI job fails by default (#25). Three researchers worked in parallel; their full notes stay outside the repo.

## Options

### Dependency scan

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| **OSV-Scanner 2.8.1** | One binary reads `uv.lock`, `pnpm-lock.yaml`, `Gemfile.lock`, `Cargo.lock`, `go.mod`, and a `pom.xml` with no lockfile (resolves it). No key. 0-3 s per local test. Exit 1 on findings, 128 when no packages are found | Apache-2.0 | Yes (2026-12-22) |
| Native tools (`uv audit`, `pnpm audit`, bundler-audit, Dependency-Check, govulncheck, cargo-audit) | Six tools and six ignore formats. `uv audit` is experimental; pip-audit cannot read `uv.lock`; Dependency-Check effectively needs an NVD key and does not fail the build by default; `pnpm audit` before pnpm 11 uses endpoints reported retired | Mixed | Mixed |
| Trivy, Grype | Multi-ecosystem. Trivy exits 0 on findings unless told otherwise and had a supply-chain compromise in March 2026 | Apache-2.0 | Yes |

### SAST

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| **Semgrep CE 1.190.0** with registry `p/default` | All six languages. Fetched and ran with no login. Needs `--error` to fail on findings. Single-function analysis | Engine LGPL-2.1; rules under the Semgrep Rules License v1.0 (internal business use, no redistribution, not open source) | Yes |
| Opengrep 2.2.0 with registry `p/default` | Fork of Semgrep CE; one signed binary; cross-file taint. Ships no rules; its rules fork is archived. Fetching Semgrep's registry worked in a test, but nothing from Semgrep says it stays available to other engines | Engine LGPL-2.1; same rules licence | Yes (2026-12-16) |
| CodeQL | Not free for private repos without a paid GitHub Code Security licence | GitHub terms | Yes |
| Per-language (Bandit, Brakeman, gosec, SpotBugs + FindSecBugs, eslint-plugin-security) | Five tools, no Rust option; Brakeman is source-available, not OSI; FindSecBugs's last release is older than 12 months | Mixed | Mixed |

### E2E smoke

| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| **`@playwright/test` 1.66.1, added by the pack and our own config and spec** | Saves the exact version. Tests the production build. One spec passed in fresh Next.js 16.5.3 and create-vite 9.4.2 apps | Apache-2.0 | Yes (2026-12-17) |
| `pnpm create playwright` | Runs without prompts with `--quiet`, but saves `^1.66.1` and writes a workflow with old actions, unpinned pnpm and every browser | Apache-2.0 | Yes |

## Findings

- OSV-Scanner exit codes: 0 clean, 1 findings, 127 error, 128 no packages found ([output docs](https://github.com/google/osv-scanner/blob/v2.8.1/docs/output.md), seen 2026-12-25). In local tests a zero-dependency `uv.lock`, `pnpm-lock.yaml`, `Gemfile.lock`, `Cargo.lock` or `pom.xml` exited 128; `--allow-no-lockfiles` made each exit 0 ([flags](https://github.com/google/osv-scanner/blob/v2.8.1/cmd/osv-scanner/internal/helper/flags.go), seen 2026-12-25). The trade-off: a missing lockfile would also pass, which the frozen or locked install in the other CI jobs catches.
- It reads `uv.lock`, `pnpm-lock.yaml` and lockfile-less `pom.xml` and flagged known-bad versions in each (local tests; [scan-source docs](https://github.com/google/osv-scanner/blob/v2.8.1/docs/scan-source.md), seen 2026-12-25). It skips Maven test-scope dependencies.
- Release asset `osv-scanner_linux_amd64` v2.8.1, sha256 `57f5f728d1d2e5fe74c38e9e900d3ce707316b206360cfc3a798eb997d183b1f` ([installation](https://github.com/google/osv-scanner/blob/v2.8.1/docs/installation.md), [releases](https://github.com/google/osv-scanner/releases), seen 2026-12-25).
- The osv-scanner-action reusable workflow uploads SARIF and asks for `security-events: write`, which on a private repo needs GitHub Code Security ([reusable workflow](https://github.com/google/osv-scanner-action/blob/v2.8.1/.github/workflows/osv-scanner-reusable.yml), [SARIF upload](https://docs.github.com/en/code-security/how-tos/find-and-fix-code-vulnerabilities/integrate-with-existing-tools/upload-sarif-file), seen 2026-12-25). A plain step avoids it.
- OSV-Scanner does not check the Go standard library by default; govulncheck does, against the `go` on PATH, and has no way to silence a finding. Local test: Go 1.26.4 gave 14 stdlib findings on a small `net/http` program, Go 1.27.5 none ([govulncheck](https://pkg.go.dev/golang.org/x/vuln/cmd/govulncheck), seen 2026-12-25). govulncheck-action installs `@latest`, so it is not pinned ([action.yml](https://github.com/golang/govulncheck-action/blob/v1.1.0/action.yml), seen 2026-12-25); `go run golang.org/x/vuln/cmd/govulncheck@v1.11.0` is.
- Trivy compromise advisory ([GHSA-69fq-xp46-6x23](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23), seen 2026-12-25).
- Semgrep Rules License v1.0: "You may use the rules only for your own internal business purposes"; no redistribution ([rules licence](https://semgrep.dev/legal/rules-license/), page updated 2024-12-13, seen 2026-12-25). Semgrep calls it "not an open source license" ([Semgrep vs Opengrep](https://docs.semgrep.dev/faq/comparisons/opengrep), seen 2026-12-25). So Buildstrata never copies the rules; the generated CI fetches them.
- `p/default` was served anonymously (HTTP 200) and ran with no login on Semgrep CE 1.190.0 and Opengrep 2.2.0 (local tests, 2026-12-25). Without `--error`, Semgrep exited 0 despite findings.
- Opengrep ships no rules; `opengrep/opengrep-rules` is archived, last commit January 2025, Commons Clause ([repo](https://github.com/opengrep/opengrep-rules), seen 2026-12-25).
- CodeQL's terms exclude private repos without a paid licence ([CodeQL CLI licence](https://github.com/github/codeql-cli-binaries/blob/main/LICENSE.md), seen 2026-12-25).
- `@playwright/test` 1.66.1 published 2026-12-17; Node 22, 24 or 26 ([releases](https://github.com/microsoft/playwright/releases), [intro](https://playwright.dev/docs/intro), seen 2026-12-25). Playwright's CI docs advise against caching browsers: restoring takes about as long as downloading ([CI docs](https://github.com/microsoft/playwright/blob/release-1.66/docs/src/ci.md), seen 2026-12-25). `install --with-deps --only-shell chromium` installs one headless shell and its OS packages ([browsers](https://playwright.dev/docs/browsers), seen 2026-12-25).
- Vitest's default include picks up `e2e/*.spec.ts` and fails on Playwright's `test()`; excluding `e2e/**` fixes it (local test, Vitest 5.1.2; [include](https://vitest.dev/config/include), seen 2026-12-25).
- Next.js recommends testing the production build ([Playwright guide](https://nextjs.org/docs/app/guides/testing/playwright), seen 2026-12-25); `vite preview` with `--strictPort` stops Vite moving to another port ([static deploy](https://vite.dev/guide/static-deploy), seen 2026-12-25).

## Not verified

- Nothing ran on `ubuntu-latest`; the local tests were on macOS arm64. The first CI runs check that.
- Whether each real starter, with its framework's dependencies, passes OSV-Scanner and `p/default` today. The implementation runs both on every pack before the PR (the SAST test on a hand-written Go file failed `go.lang.security.audit.net.use-tls.use-tls`).
  - Checked in the stack-packs CI of PR #33 (2026-12-25): all 9 starters pass OSV-Scanner, and Go passes govulncheck and Semgrep. Two failed `p/default` until fixed: Rails' generated `config/environments/{development,test}.rb` (`ruby.rails.security.audit.detailed-exceptions`, right there and written by Rails, so a Rails repo's SAST step passes `--exclude` for those two files; a `.semgrepignore` would replace Semgrep's default ignore list ([Semgrep docs](https://semgrep.dev/docs/ignoring-files-folders-code), seen 2026-12-25), and pack commands cannot carry an inline script to add `nosemgrep`) and our React + Vite `nginx.conf` (`generic.nginx.security.header-redefinition`, so the cache header moved to server level through a `map`).
  - Repos with no manifest at all (checked 2026-12-25 with OSV-Scanner 2.8.1): `scan source --allow-no-lockfiles -r .` exits 0 on an empty repo, a Terraform-only repo, a Flutter `pubspec.yaml` without a lock, and the golden infra and mobile repos; without the flag the Terraform-only repo exits 128. So the dependency scan does not fail repos without a stack pack either.
- That anonymous access to the Semgrep registry stays available; no Semgrep statement guarantees it.
- `p/default` is not pinned even with a pinned engine; checking out `semgrep/semgrep-rules` at a commit would pin it, untested.
- Rust SAST coverage in `p/default` is thin (11 rules).
- Browser install time and size on `ubuntu-latest`.

## Recommendation

- **Dependency scan: OSV-Scanner 2.8.1** in every repo, as a plain step that downloads the release binary and checks its sha256, run as `scan source --allow-no-lockfiles -r .`. Go repos also run govulncheck v1.11.0 with the pack's pinned Go. Runner-up: native tools per toolchain. They lost on six tools to pin, an experimental uv command and an NVD key for Maven.
- **SAST: Semgrep CE 1.190.0** via `uvx semgrep==1.190.0 scan --config p/default --error`, when G3 includes SAST. Runner-up: Opengrep 2.2.0. It has the better engine (cross-file taint), but it depends on Semgrep continuing to serve its registry to another engine. Semgrep's own engine fetching Semgrep's own rules is the supported pairing. Swapping later is one line.
- **Secret scan**: the existing `block-secrets.py` step, when G3 includes it. **DAST on staging**: not generated; a staging URL does not exist at bootstrap. The README's "Not generated yet" names it.
- **E2E**: the web packs add `@playwright/test@1.66.1` and write `playwright.config.ts` and `e2e/smoke.spec.ts`; the pack format gains one optional command, `e2e`. CI installs Chromium's headless shell each run, uncached.
- **Pack format**: the scanners are the same for every toolchain, so packs get no `security` command; only `e2e` is added.
