# 0024. Installing the project's programs after one yes

Status: Proposed

Date: 2026-12-27

## Context

A generated project needs programs on the developer's machine: uv, Node.js and pnpm, Go, Rust, Ruby, Java, Lefthook, Terraform or OpenTofu, and Docker. Until now Buildstrata only printed where to get them. In the group 1 trial (#80) Node.js was too old, the web app's generator never ran, and the developer had to install the programs by hand before anything worked. The maintainer asked for Buildstrata to install them, after asking. The install skill's rule "Ask nothing" covers Claude Code plugins, which change nothing outside Claude Code. Programs are different: they change the machine. Research: [docs/research/2026-12-27-toolchain-install.md](../research/2026-12-27-toolchain-install.md).

## Decision

1. **One plan, one question.** `skills/install/scripts/programs.py` works out the programs the profile's repos need, the same way generate writes each repo's `.buildstrata/tools.json`. It checks each one the way `make setup` and doctor do: the person's own PATH first, from an empty folder. It prints the ones that are missing or too old, each with the exact command it would run. The install skill and bootstrap (before the generators run) show that plan and ask once: `Install the missing programs now?`, with the options `Install them`, `Show the commands, I'll run them` and `Skip`. The script refuses `--install` without `--yes`, and the skills pass `--yes` only after "Install them".
2. **What runs comes only from Buildstrata's data**, the `setup` entries in `data/repo-tools.yaml`. It never comes from a repo or a profile. Every command is the vendor's own user-level installer, pinned to a version, or the OS package manager's command (Homebrew, winget) where there is no such installer, pinned as far as that manager allows; none uses sudo. No download is ever piped into a shell (the rule `scripts/build_install_set.py` already applies to plugin installs). A vendor script is listed by a version-pinned URL and its sha256; `programs.py` downloads it, refuses to run it when the hash differs, and only then runs it with `sh`:
   - uv 0.14.0 (astral.sh's script for that version);
   - Node.js 22.22.3 (the Node packs' first floor, which their CI and images use; was 24.24.0 until #102 found
     two Node majors in one repo) through nvm v0.42.0's script, then `nvm install`;
   - pnpm at the repo's exact version through pnpm's install script, pinned to one commit;
   - rustup 1.29.4's `rustup-init.sh` with no default toolchain (the repo's `rust-toolchain.toml` picks the version);
   - golangci-lint 2.16.0 through its script at that tag;
   - Lefthook 2.3.3 through npm.
   A test keeps every `setup` entry free of download-to-shell pipes and checks each script entry has a 64-character hash. When a vendor changes a pinned script, the install stops with "not the file Buildstrata checked" until a maintainer reviews it and updates the hash.
   Shell profile edits are turned off (`UV_NO_MODIFY_PATH`, `PNPM_NO_MODIFY_PATH`, `PROFILE=/dev/null`), and the report ends with "☐ Open a new terminal".
3. **When I11 chose mise, mise is the only path.** mise v2026.12.19 is installed first when it is missing (its release's `install.sh`, hash-checked the same way, which in turn checks the mise binary), then each program with `mise use -g <tool>@<version>`.
4. **What needs the person is shown, never run:** anything that needs sudo, a licence or a GUI. That covers Docker always (its licence terms and admin rights), Java on macOS and Linux without mise, and Go and Ruby on Linux without mise. These become ☐ steps.
5. **Checked again afterwards** with the same check and floor, and the report says what is still missing. The exit code is 0 when nothing is missing and 1 when something still is.
6. **`make setup` offers the same install, from the repo alone.** Each generated repo's `scripts/check-tools.sh` (which `make setup` runs first) carries the same commands, rendered from the same data at generation time (`repo_tools.setup_command` and `shell_line`, shared with `programs.py`), so a teammate with no Buildstrata or Claude Code gets them too. When a program is missing or too old it shows the exact commands and asks `Install them now? [y/N]`; `make setup YES=1` answers yes, and with no terminal and no `YES` the answer is no. It then checks again. A program another command needs (golangci-lint for `make lint`) is offered but does not stop setup. Programs that installers put in their own folders (nvm's Node, npm's Lefthook) are linked into `~/.local/bin`, a downloaded SDK archive (Flutter) is unpacked under the home folder and linked there too, and the Makefile adds those folders after the person's own PATH, so the dependency install in the same run finds them.
7. **Doctor never installs.** It reports these programs as warnings (#80): Buildstrata works without them, the project does not.

## Options considered

- **A, the decision:** one question, then each vendor's user-level installer, or mise when I11 chose it.
- **B: always install mise.** It lost because it overrides the person's I11 answer and adds shell activation they declined.
- **C: OS package managers (Homebrew, apt, dnf).** They lost on pinning (Homebrew keeps only majors) and on sudo (every apt or dnf vendor repository needs it).
- **D: print where to get them** (the previous behaviour). It lost because the trial failed exactly there.

## Consequences

- One more question in bootstrap and install, and only when something is missing.
- The pins in `data/repo-tools.yaml` (`setup.pin`, mise, nvm) go stale. `scripts/pin-cli-versions.py` should refresh them before each release; this is a follow-up.
- Windows commands come from the research and have not been run on Windows yet (doctor's Windows status, ADR 0013).
- A program installed but not yet on PATH counts as installed for the check, and the report says to open a new terminal.
