# 0027: One setup command on every system, through a committed mise launcher

- Status: Proposed
- Date: 2026-12-27
- Issue: #84
- Research: [docs/research/2026-12-27-one-setup-command.md](../research/2026-12-27-one-setup-command.md)
- Builds on: [0024](0024-install-programs-with-one-consent.md) (install the programs after one yes), [0023](0023-run-it-locally.md) (`make up`)

## Context

After bootstrap, a developer, or a teammate who clones the repo later, should get from a fresh clone to a passing test run with one command, on macOS, Linux and Windows. `make setup` checks the programs and, since ADR 0024, offers to install them, but Windows has no `make`, a new Mac has none until the Xcode Command Line Tools are in, and the recipes and check script need a Unix shell. The closing message of bootstrap does not name the command.

## Decision

1. **Every generated repo commits a mise launcher**, `bin/mise` and `bin/mise.cmd`, written by `mise generate install-script --version <pin> --write ./bin/mise --windows` at the mise version Buildstrata pins (`skills/bootstrap/scripts/setup_files.py`, `MISE_VERSION`). Each downloads that mise once, checks it against the SHA-256 sums embedded in the launcher, and needs no admin rights. They are kept in `templates/mise-launcher/bin/` and refreshed by `scripts/pin-mise-launcher.sh` (`--check` in CI), never edited by hand.
2. **One entry point per system**: `./setup` (macOS, Linux, WSL) and `.\setup.cmd` (Windows, PowerShell or Command Prompt); `make setup` calls the same. Each runs `bin/mise install`, then `bin/mise run setup`.
3. **The commands are mise tasks** in the repo's generated `mise.toml`: setup, and one task per pack command (dev, test, lint, format, typecheck, migrate and the rest), written from the same pack commands as the Makefile's targets, so `make test` and `bin/mise run test` run the same line (`tests/bootstrap/test_setup_files.py` checks every pack). The Makefile keeps running the commands itself, so it works without mise; `make setup` runs `./setup`. On Windows a task runs in cmd: `./mvnw` becomes `mvnw.cmd` and `bin/rails` becomes `ruby bin/rails` (`run_windows`). In a repo of several apps each app's task runs in its folder (`backend:test`) and the repo-wide task depends on them all (mise runs dev servers side by side).
4. **`setup` does, in order**: say that it installs the tools pinned in `mise.toml` (running it is the consent: everything goes into the person's own folders); `bin/mise install`; then the `setup` task: the project's dependencies (the pack's `install` command, once its manifest exists), `.env` from `.env.example` when there is none (never overwritten), the git hooks, then `scripts/check-tools.sh` (ADR 0024's check, which also offers the few tools mise does not cover, and names what only the person can do: Docker, Xcode, Android licences, Git for Windows, C++ Build Tools, sign-ins). `make setup` then installs the Buildstrata plugins when Claude Code is there. Safe to run again; it fails only when something the project needs is missing.
5. **Whatever I11 says**, the launcher is used, without shell activation and without editing the person's shell files: their own version manager keeps working outside the project. I11 = mise only adds the suggestion to activate mise in their shell. Tools are shared across projects in mise's data folder (not `--localize`: a per-project copy repeats large SDKs).
6. **The closing message and the README** name the command for each system first:

   ```
   Next: set up the project. This installs the languages, tools and dependencies.
     cd <repo>
     macOS, Linux:  ./setup       (or: make setup)
     Windows:       .\setup.cmd
   ```
7. `.gitattributes` keeps LF on `setup` and `bin/mise` and CRLF on `.cmd` files; both Unix launchers are written executable.

## Options considered

- **A, the decision:** committed mise launcher and mise tasks.
- **B: `setup.sh` plus `setup.ps1` with each vendor's installer.** Lost on keeping two scripts in step for every stack, and on PowerShell's default block on scripts.
- **C: just or Task.** They need installing first and do not install languages.
- **D: GNU make on Windows.** Needs installing first, and the recipes still need a Unix shell.
- **E: WSL only.** Needs admin rights and a restart; supported, not required.
- **F: dev containers.** Need Docker first, and do not suit mobile work.

## Consequences

- Every project depends on mise (MIT). Its first run downloads mise and each language; strict Windows application-control policies can block it, and company networks must allow the download hosts.
- The mise pin goes stale like the others: the launcher refresh joins the pin scripts before each release.
- Some pack commands have a Windows form (`mvnw.cmd`, `ruby bin/rails`); tasks pick it by OS. Hooks that call `python3` need a Windows fallback.
- Not yet verified on Windows 11 or a clean Mac (research note, "Not verified"); CI runs setup on ubuntu-latest, macos-latest and windows-latest as part of #84's "done when".
