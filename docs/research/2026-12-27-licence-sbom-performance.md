# Licence check, SBOM and performance budgets in generated projects (G6, H10)
Date: 2026-12-27   Needs: G6 and H10 are asked and saved but nothing is generated (#55). Every pack, one tool where one is enough, pinned by version and checksum like the CI scanners of ADR 0010, no new account or secret, a failed check never looks like a clean one, and nothing that only one stack can use where a stack-neutral way exists.

G6 options: "Block GPL / AGPL in client projects + SBOM at each release", "Report only", "None". H10 options: "API p95 under 500 ms, Lighthouse 90+ on key pages, JS bundle size limit in CI", "API p95 only", "None" (`data/questionnaire.yaml`).

## Options

### G6: licence check and SBOM

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| OSV-Scanner 2.8.1, already pinned in `ci.yml` (ADR 0010) | `scan source --licenses` adds each package's licence from deps.dev; `--format cyclonedx-1` / `spdx-2-3` writes an SBOM ([license scanning](https://google.github.io/osv-scanner/usage/license-scanning), and `--help` of the 2.8.1 binary, run 2026-12-27) | Apache-2.0 | Yes, Google |
| Syft 1.58.0 for the SBOM | CycloneDX and SPDX from a directory or an image ([repo](https://github.com/anchore/syft), release 2026-12-16) | Apache-2.0 | Yes, Anchore |
| GitHub's dependency-graph SBOM export | SPDX from the REST API ([docs](https://docs.github.com/en/rest/dependency-graph/sboms)); the docs say the endpoint closed on 2026-11-13 | n/a | Closed |
| A licence checker per language (license-checker, pip-licenses, go-licenses...) | One per toolchain; ADR 0010 rejected per-language scanners for the same reason | Mixed | Mixed |

### H10: performance budgets

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| k6 2.4.0 for API p95 | `thresholds: {http_req_duration: ['p(95)<500']}` fails the run with a non-zero exit ([thresholds](https://grafana.com/docs/k6/latest/using-k6/thresholds/)); release 2026-11-12, `k6-v2.4.0-linux-amd64.tar.gz` sha256 `5a5ecf23…bb87` from the release's `checksums.txt` (checked 2026-12-28) | AGPL-3.0 ([README](https://github.com/grafana/k6)); run as a tool, nothing of it is shipped | Yes, Grafana |
| Lighthouse CI (`@lhci/cli` 0.18.0) | `lhci autorun` with `assert.assertions["categories:performance"] = ["error", {minScore: 0.9}]`; `upload.target: filesystem` keeps reports in the run instead of public temporary storage ([configuration](https://github.com/GoogleChrome/lighthouse-ci/blob/main/docs/configuration.md), seen 2026-12-27); npm 2026-12-17 | Apache-2.0 | Yes, Google Chrome |
| size-limit 14.3.0 + `@size-limit/file` | Fails CI when built files pass a limit ([repo](https://github.com/ai/size-limit)); a dev dependency in every web pack's `package.json` and lockfile | MIT | Yes |
| The gzipped size of the build's JS, measured in the CI step | `find` + `gzip -9c | wc -c` over the client build folder; needs only the folder per pack | n/a | n/a |

## Findings
- OSV-Scanner's JSON with `--licenses` lists every package and its licences (`results[].packages[].licenses`), so "block GPL / AGPL" can be read exactly: Django BSD-3-Clause, requests Apache-2.0, mysql-connector-python "non-standard" (tested 2026-12-27 on a sample `requirements.txt`). An allowlist (`--licenses=MIT,...`) would also fail on MPL-2.0 and every "non-standard" licence.
- deps.dev reports some GPL-with-exception packages as "non-standard", so a GPL package can hide there: the check lists those for a person to read; it cannot block them. LGPL is not GPL for this purpose; an `A OR B` licence is blocked only when every choice is GPL (classifier tested 2026-12-28 on AGPL-3.0-only, LGPL-2.1, "MIT OR GPL-2.0", "GPL-3.0 AND MIT" and a package with no licence).
- Without `--all-packages`, the CycloneDX output lists only packages with a known vulnerability (4 of 10 components in the sample); with it, all 10. Output is CycloneDX 1.7 (tested 2026-12-28).
- OSV-Scanner exits 1 whenever a vulnerability is found, in every mode, so the licence and SBOM steps accept 0 and 1 and fail on anything else.
- web.dev's budget guide gives "less than 170 KB of JavaScript on mobile" for the critical path, from Alex Russell's work; Russell's range is 130–170 KB gzipped ([performance budgets 101](https://web.dev/articles/performance-budgets-101), [Smashing Magazine 2021](https://www.smashingmagazine.com/2021/01/front-end-performance-setting-realistic-goals/), seen 2026-12-28). The CI step counts every chunk of every route, not only the critical path, so its starting limit is set higher (300 KB) and is meant to be lowered by the team.
- Client build folders: Next.js `.next/static`, React + Vite `dist/assets`, SvelteKit `.svelte-kit/output/client`, Nuxt `.output/public/_nuxt`, Angular `dist/app/browser`, Shopify app `build/client` (from each pack's build and drop lists).
- API p95 and Lighthouse need a running app. The generated deploy already calls the environment's `APP_URL` (`WEB_URL` for the web app of an apps repo) after each deploy, so both run there, against staging, not in a CI job that would have to start every stack.

## Not verified
- How complete deps.dev licence data is for Rust, PHP and .NET.
- Lighthouse scores on a shared runner vary; three runs and the median is the usual remedy, not measured here.
- Each web pack's starter bundle against the 300 KB limit: not measured for every pack; the #82 trial checks one.

## Recommendation
G6: OSV-Scanner for both, the scanner the projects already pin. A `Licence check` CI job fails on GPL or AGPL for "Block...", warns for "Report only", and lists unnamed licences in the job summary. The release workflow writes `sbom.cdx.json` with `--all-packages` and attaches it. Runner-up: Syft for the SBOM, which lost because it adds a second tool and pin for a file the scanner already writes.

H10: the bundle's gzipped size measured in a CI job for a web pack (new pack key `bundle`); k6 and Lighthouse CI against the app's `APP_URL` after each deploy to staging, never production. Runner-ups: size-limit, which lost because it adds a dependency to every web pack's lockfile for one number; a CI job that starts the app, which lost because it needs a start recipe per stack and measures a runner, not an environment.
