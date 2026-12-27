# How should a generated project audit its packages for known vulnerabilities once a month?
Date: 2026-12-27   Needs: runs with no code change (schedule and by hand); reuses the ADR 0010 scanners and pins; tells a failed scan from a clean one; leaves one issue someone can own and does not open duplicates; least token permissions; no list of open vulnerabilities in a public issue; no extra credentials.

Asked for in #87: "the project should have an audit that runs every month to see if the packages used have any vulnerability, and files a GitHub issue."

## Options
| Option | Facts that matter | Licence | Maintained? |
|---|---|---|---|
| A scheduled workflow running the ci.yml scanners and keeping one issue (chosen) | OSV-Scanner v2.8.1 is already pinned with its checksum in the generated `ci.yml` (ADR 0010); govulncheck v1.11.0 likewise for Go | OSV-Scanner Apache-2.0; govulncheck BSD-3-Clause | Yes; both are Google projects with 2026 releases |
| A `schedule` trigger on `ci.yml` | Reruns lint, tests and build; a failed run opens no issue | - | - |
| Dependabot alerts only | Find new advisories without a code change, but are a repository setting an admin turns on, and open no issue ([GitHub docs](https://docs.github.com/en/code-security/concepts/supply-chain-security/dependabot-alerts), seen 2026-12-27) | GitHub service | Yes |
| A scanner per language (`npm audit`, `pip-audit`, ...) | Rejected in ADR 0010: one tool reads every lockfile | various | - |

## Findings
- OSV-Scanner exit codes, tried locally with v2.8.1 on 2026-12-27 on a sample `requirements.txt`: 1 with findings, 0 clean; `--allow-no-lockfiles` turns "no package found" (128) into 0, which is why `ci.yml` passes it and the audit must not. 127 and other codes are errors ([OSV-Scanner docs, output](https://google.github.io/osv-scanner/output/), seen 2026-12-27).
- `--format json --output-file` writes `results[].packages[].groups[]` (ids, `max_severity` as a CVSS score) and the full advisories with their `affected[].ranges[].events[].fixed` versions; the fixed version can be read per package from them (checked locally, 2026-12-27).
- An `osv-scanner.toml` in a scanned folder skips the IDs it lists, each with a reason and an optional `ignoreUntil` date; it applies to its own folder only, or to all with `--config` ([OSV-Scanner configuration](https://google.github.io/osv-scanner/configuration/), seen 2026-12-27). CI and the audit both read it.
- govulncheck exits 3 when it finds a vulnerability in text mode and 0 when there is none ([pkg.go.dev, govulncheck](https://pkg.go.dev/golang.org/x/vuln/cmd/govulncheck), seen 2026-12-27).
- GitHub disables a scheduled workflow in a public repository after 60 days without repository activity ([Events that trigger workflows, schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule), seen 2026-12-27).
- `GITHUB_TOKEN` with `issues: write` can create labels and issues; `gh label create --force` updates a label that exists ([gh manual](https://cli.github.com/manual/gh_label_create), seen 2026-12-27). The `gh` CLI and `jq` are on GitHub's `ubuntu-latest` image.
- The repository's visibility is readable at run time with `gh api repos/{owner}/{repo} --jq .visibility`, so no question is needed for the public case.

## Not verified
- The full audit has not run on GitHub yet; the scan and the findings filter were tried locally. The first generated project to run it should be checked once (#82 trial).
- govulncheck's text output counts findings by the `Vulnerability #` lines; a format change in a later version would change the count, not the pass or fail.

## Recommendation
A workflow, `dependency-audit.yml`, in every generated repo that has a stack pack, when N1 is GitHub Actions. Monthly and `workflow_dispatch`. Same scanners, versions and checksum as `ci.yml`. One open issue labelled `dependency-audit`, updated in place, closed when clean; the run fails and the issue is untouched when the scan fails; "no packages" leaves an open issue alone. Every severity is reported, as in CI. A public repo's issue gives only the count. The issue is on GitHub even when the tracker (I5) is Linear or Jira: no extra credentials. Runner-up: Dependabot alerts alone, which lose on "an issue someone can own" and on needing an admin; the README recommends turning them on as well.
