# Where a generated repo's tools come from, and how to tell people to install them

Date: 2026-12-26   Needs: one list of the programs each generated repo needs, for `make setup` (#48) and `buildstrata:doctor` (#56); for each, a check that does not change the machine, and an install pointer that is the project's own, current page; no new default tool, version or installer is chosen here.

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| Point to each project's own install page (chosen) | Every page below answered HTTP 200 on 2026-12-26; the versions come from the packs' `toolchain.floor`, already decided in ADR 0009 | n/a | n/a |
| Install the tools from `make setup` | Changes the machine from a Makefile, per OS and package manager; the trial showed `go install` of Lefthook fails on Go 1.27 (#48) | n/a | n/a |
| A version manager (mise / asdf) installs them | That is I11's answer, and `.tool-versions` is not generated yet (#55); the check must work without it | n/a | n/a |

## Findings
- Go: https://go.dev/doc/install (HTTP 200, seen 2026-12-26). [S]
- Node.js: https://nodejs.org/en/download (200, seen 2026-12-26). [S]
- pnpm: the exact version each node-pnpm pack pins (`toolchain.pnpm`, 12.30.1) is published on npm (`registry.npmjs.org/pnpm/12.30.1`, seen 2026-12-26), so `npm install -g pnpm@<version>` installs the same version CI uses. [S]
- uv: https://docs.astral.sh/uv/getting-started/installation/ (200, seen 2026-12-26). The python-uv packs' floor is the Python version uv installs, so doctor checks only that uv is there. [S]
- Ruby: https://www.ruby-lang.org/en/documentation/installation/ (200, seen 2026-12-26); Bundler with `gem install bundler`. [S]
- Java: https://dev.java/download/ (200, seen 2026-12-26), worded as "for example" so no JDK vendor is chosen. [S]
- Rust: https://rustup.rs (200, seen 2026-12-26). [S]
- golangci-lint: the install line the Go pack already prints, `https://golangci-lint.run/install.sh` (200, seen 2026-12-26), pinned at v2.16.0. [S]
- Lefthook: https://lefthook.dev/install (200; `/installation/` is 404, seen 2026-12-26); the npm package `lefthook` is published (2.3.3, `registry.npmjs.org/lefthook/latest`, seen 2026-12-26). `go install` of it fails to build on Go 1.27.5 (group 1 trial, #48), so the hint is npm first. [S]
- Docker: https://docs.docker.com/get-started/get-docker/ (200, seen 2026-12-26). [S]
- The version checks run from an empty folder: in a repo, a `go.mod` `toolchain` line or a `package.json` `packageManager` can make the check fetch and run another toolchain (security review of #61). [S]

## Not verified
- That each page stays at the same address; the list is data, so a moved page is a one-line change.
- `java -version` on Java 25 builds that print no minor version: doctor then says "Could not check" rather than guess [U].
- Windows: the hints are written for macOS and Linux; doctor is not tested on Windows yet (ADR 0013) [U].

## Recommendation
Point to the projects' own pages and the versions the packs already pin, from one data file read by both checks. Installing the tools from `make setup` lost: it changes the machine per OS, and the trial showed one such install failing. Recorded as an extension of ADR 0013 (doctor checks) and #48.
