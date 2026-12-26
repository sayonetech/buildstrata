# 0017. Pin the command-line tools install puts on a machine

Status: Accepted

Date: 2026-12-26

## Context

Issue #65: `defaults/plugins.yaml` pinned every plugin and skill, but most command-line tools `buildstrata:install` installs (language servers, vendor CLIs) came at whatever version was newest that day. Two developers a week apart could get different tools, and a broken release reached every new machine at once. It already had: TypeScript 7 has no `tsserver`, which typescript-language-server needs, so the unpinned install broke the TypeScript language server. Research: [docs/research/2026-12-26-cli-pins.md](../research/2026-12-26-cli-pins.md).

## Decision

1. **npm, gem, `go install` and `uv tool install` commands install an exact version.** The version lives in the item's `cli.version`, and each command writes `{version}` where it goes (`npm install -g pyright@{version}`, `gem install ruby-lsp -v {version}`, `go install …/gopls@v{version}`, `uv tool install code-review-graph=={version}`), as `data/repo-tools.yaml` already does. `scripts/build_install_set.py` fills it in and refuses such a command without `{version}`, with `@latest`, or with a version that is not exact.
2. **A maintainer refreshes the pins before each release** with `scripts/pin-cli-versions.py` (`--check` reports, without it rewrites), like `pin-base-images.py`. It asks npm, RubyGems, the Go proxy or PyPI for the newest stable release.
3. **A version held on purpose is written into the command by hand**, with a comment, and the script leaves it alone: `typescript@6.0.3` until typescript-language-server supports TypeScript 7.
4. **`doctor` compares** the version a pinned tool prints with its pin: the pin or newer is OK (a developer may update on purpose), older needs fixing (`/buildstrata:install`), no version printed is "could not check". `install` installs a pinned tool again when the one on the machine is older.
5. **Homebrew, winget and rustup installs stay unpinned**: those installers cannot take a version for these formulas. `doctor` shows the version it finds. rust-analyzer is pinned per repo instead: the Rust pack's `rust-toolchain.toml` lists it, so it follows the repo's Rust version.
6. kotlin-lsp's install is macOS only (the JetBrains tap formula is), so Linux gets the manual step.

## Options considered

- **A floor checked by doctor, installs unpinned**: two machines still differ, and a broken release still lands on day one.
- **Unpinned, doctor reports the version**: the same, with nothing to compare against.

## Consequences

- A pin only fixes the tool's own code: a global npm install has no lockfile, so its dependencies resolve within their ranges at install time.
- The pins age between releases; the release checklist runs the script.
- Some tools need a newer Node 22 than doctor's floor of 22 (typescript-language-server 22.22.2, @forge/cli 22.23.4). That floor is not changed here.
- The code-review-graph MCP server still runs `uvx code-review-graph` unpinned, and agent-browser's manual step stays at 0.31.1; both are left for later.
