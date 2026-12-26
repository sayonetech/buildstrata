# 0013. What `buildstrata:doctor` checks, and how items declare sign-in checks

Status: Accepted (decided by the maintainer on 2026-12-26)

Date: 2026-12-26

## Context

Issue #13 asks for `/buildstrata:doctor`: one read-only command that says what is missing, signed out or out of date on a machine, and how to fix each. The install plan (`install-set.json`, built from `defaults/plugins.yaml`) says what should be there, but holds no way to check a sign-in and no minimum versions. The issue's open questions were which minimum versions count as supported (roadmap question 5) and which sign-ins can be checked without side effects. Research: [docs/research/2026-12-26-doctor-checks.md](../research/2026-12-26-doctor-checks.md).

## Decision

1. **`doctor.py` reuses the installer.** It imports `install.py` for the plan selection, the profile conditions and the detection (`claude plugin list --json`, the marketplace source check, CLI `check` commands, skill checkout paths). It never calls an install, update or sign-in. It is standard-library Python, so it runs without PyYAML. Each line is **OK**, **Needs fixing** (with one exact fix) or **Could not check** (with why). Exit 0: nothing needs fixing; 1: something does; 2: it could not run.
2. **A new optional `signin` list** in an item's `install:` block, copied into `install-set.json`:

   ```yaml
   signin:
   - check: gh auth status --active --hostname github.com   # read-only; exit 0 = signed in
     if_supported: --no-refresh      # added when the tool's help lists it, so the check never rewrites a token
     fix: gh auth login
     when: F6 = GitHub               # optional, as for other parts
   ```

   Only checks that are read-only and whose exit code means "signed in" are allowed; they run as plain words, never through a shell, and the build rejects shell characters in them. `verifies: false` marks a check that cannot prove the sign-in still works, and it is reported as "Could not check" with its note. An item whose sign-in cannot be checked read-only says why with `unverifiable` instead of `check`. In v1: gh and AWS (`aws sts get-caller-identity`) are checked; Azure (`az account show`) has `verifies: false`; Forge, Slack, the Agents Toolkit and Shopify are `unverifiable`. MCP sign-ins come from `claude mcp list` ("Needs authentication" → "run /mcp and sign in").
3. **Minimum versions** live in a new `requirements` block of `defaults/plugins.yaml`, copied into `install-set.json`: Claude Code 2.1.8, Python 3.11, git 2.31, gh 2.57.0, Node.js 22 (Node only when a selected item runs `npm`, `npx` or `node`; gh only when a selected item uses it). PyYAML is checked with `python3 -I`, the way the skills run.
4. **Currency.** A pinned skill checkout is compared with its pinned commit, exactly. A plugin is compared with the version the local marketplace copy lists: a different version is "Needs fixing" (`/buildstrata:install`); the same version, or none listed, is "Could not check", with the date of the copy's last refresh. Doctor never refreshes a marketplace.
5. **Windows** is not checked in v1 (roadmap question 5 stays open for it).

## Options considered

- **Sign-in checks per item in the plan (chosen)** against hard-coded checks in `doctor.py` (a second list beside the plan, which can drift) and commands guessed from the `after_install` text.
- **Floors from upstream support and the features used (chosen)** against no floors (misses "too old", one of the failures the issue names).
- **Comparing with the local marketplace copy (chosen)** against refreshing it first (writes to the machine) and `plugin list --available` (lists only plugins that are not installed).

## Consequences

- `defaults/plugins.yaml` gains `requirements` and per-item `signin`; `scripts/build_install_set.py` validates and copies them, and rejects a `signin.check` that pipes a download into a shell, like `cli.check`.
- Doctor installs, configures and signs in to nothing, but two reads can touch caches: `claude mcp list` starts each stdio server to health-check it (an `npx` or `uvx` server may download its package; `--no-mcp` skips it), and `aws sts get-caller-identity` may refresh cached SSO or role credentials under `~/.aws`. Git reads use `--no-optional-locks`.
- A read command that fails or times out gives "Could not check", never "not installed".
- `claude mcp list` runs from the home folder, so a project's own `.mcp.json` server cannot pass for a user-level one; its status lines are trusted whatever its exit code (which is not documented). Where the home folder is not trusted, stdio servers show "Not checked" and are reported as "Could not check".
- A plugin is "Needs fixing" only when the local marketplace copy lists a strictly newer version; an older or differently written version is "Could not check".
- `gh auth status` and `aws sts get-caller-identity` need the network: offline, they report "Needs fixing", and the fix says "or you are offline".
- The marketplace copy's layout is not documented as stable; anything unexpected becomes "Could not check".
- Raising a floor is a one-line change in `defaults/plugins.yaml`, through `decide`.
- Extended after the group 1 trial ([#56](https://github.com/sayonetech/buildstrata/issues/56)): with `--profile`, doctor also checks the programs each generated repo needs (its toolchain at the pack's `toolchain.floor`, pnpm, Lefthook when I9 picks it, Docker for containers, golangci-lint for Go's lint). It reads them from the repo's `.buildstrata/tools.json`, which `generate.py` writes from `data/repo-tools.yaml` and the packs, the same list the repo's `make setup` checks first ([#48](https://github.com/sayonetech/buildstrata/issues/48)), so the two cannot drift apart.
- A connector a plugin brings that waits for its first sign-in, or whose sign-in server lacks dynamic client registration, is "Optional", not "Needs fixing"; a server two plugins bring, which Claude Code lists once, is checked once ([#50](https://github.com/sayonetech/buildstrata/issues/50)).
