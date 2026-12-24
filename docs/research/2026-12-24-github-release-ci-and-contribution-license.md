# GitHub CI, releases, npm publishing and the contribution license
Date: 2026-12-24   Needs: GitHub-only tooling; low friction for first-time contributors; Claude Code users must actually receive updates; no long-lived publish tokens; Apache-2.0 kept as is.

## Options
| Question | Options | Chosen |
|---|---|---|
| Contribution license | CLA; DCO sign-off; nothing (inbound = outbound only) | DCO 1.1, checked in CI |
| Release automation | release-please; semantic-release; Changesets; manual tags | release-please (manifest mode) |
| npm publishing | NPM_TOKEN secret; trusted publishing (OIDC) | Trusted publishing |
| Dependency updates | Renovate; Dependabot | Dependabot (built into GitHub) |
| Third-party credit | NOTICE; ACKNOWLEDGMENTS.md | ACKNOWLEDGMENTS.md; NOTICE only for our copyright |

## Findings
- Apache-2.0 section 5 already licenses contributions under the project's terms; a CLA adds process on top ([Chef](https://www.chef.io/blog/introducing-developer-certificate-of-origin), seen 2026-12-24). A CLA can grant rights broad enough to relicense, which critics cite as a risk ([K. Mitchell, "DCO Not CLA"](https://writing.kemitchell.com/2021/07/02/DCO-Not-CLA); [CERN OSPO](https://ospo.docs.cern.ch/recommendations/CLAs-and-DCOs)).
- OpenStack replaced its CLA with the DCO for all contributions on 2025-05-20 to align with the Linux kernel and lower contributor friction ([resolution](https://governance.openstack.org/tc/resolutions/20250520-replace-the-cla-with-dco-for-all-contributions.html)); GitLab and Keycloak made the same move ([GitLab](https://about.gitlab.com/blog/gitlab-switches-to-dco-license/), [Keycloak](https://www.keycloak.org/2023/10/dco.html)). Linux Foundation guidance covers both ([LF](https://bestpractices.linuxfoundation.org/ip/contribution-mechanisms.html)).
- DCO 1.1 text: [developercertificate.org](https://developercertificate.org/) (fetched verbatim).
- npm trusted publishing with OIDC is generally available since 2025-07-31; needs `id-token: write`; provenance is automatic; a `NODE_AUTH_TOKEN`/`NPM_TOKEN` can override it ([GitHub changelog](https://github.blog/changelog/2025-07-31-npm-trusted-publishing-with-oidc-is-generally-available/), [npm docs](https://docs.npmjs.com/trusted-publishers), [community notes](https://dev.to/philnash/things-you-need-to-do-for-npm-trusted-publishing-to-work-46i2)).
- release-please updates extra JSON files by JSONPath and reads `release-please-config.json` / `.release-please-manifest.json` ([action README](https://github.com/googleapis/release-please-action), [customizing](https://github.com/googleapis/release-please/blob/main/docs/customizing.md)). Latest action tag v5.0.4 (git ls-remote, 2026-12-24).
- Claude Code only updates an installed plugin when its version string changes; plugin.json and marketplace.json should stay in sync ([plugin docs](https://code.claude.com/docs/en/plugins-reference), [plugin marketplaces](https://code.claude.com/docs/en/plugin-marketplaces); [bug report showing a stale pin](https://codeberg.org/CyberSys/universal-modder/pulls/108)).
- NOTICE has a specific meaning under Apache-2.0; carry forward notices only from bundled Apache works; CNCF advises a separate file for other credits ([ASF](https://infra.apache.org/licensing-howto.html), [CNCF](https://www.github.com/cncf/foundation/blob/main/license-notices.md)).
- Issue forms: YAML in `.github/ISSUE_TEMPLATE/`, `config.yml` with `contact_links` and `blank_issues_enabled` ([GitHub docs](https://docs.github.com/en/communities/using-templates-to-encourage-useful-issues-and-pull-requests/syntax-for-issue-forms)).
- `claude plugin validate` exists and checks manifests, skills and agents; `--profile` adds the plugin directory's submission checks (local CLI help, 2026-12-24).
- Pinned action versions (git ls-remote, 2026-12-24): checkout v7.0.1, setup-node v7.2.0, setup-uv v10.4.2, release-please-action v5.0.4, scorecard-action v2.6.0, codeql-action v4.39.7, upload-artifact v7.0.2.

## Not verified
- release-please v5 input names were read from the main-branch README, which still shows v4 examples; verify on the first release PR.
- Whether `claude plugin validate` needs network or sign-in in CI; verify on the first CI run.
- Which of plugin.json / marketplace.json wins when they differ; we keep both equal so it does not matter.

## Recommendation
DCO + release-please + trusted publishing + Dependabot + ACKNOWLEDGMENTS.md. Runner-up for releases: semantic-release (no release PR to review, which we want to keep for the hygiene check).
