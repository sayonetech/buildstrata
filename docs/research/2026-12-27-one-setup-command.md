# One setup command that installs the whole toolchain, on macOS, Linux and Windows (#84)

Date: 2026-12-27   Needs: after bootstrap, one command takes a fresh clone of any generated repo to a passing test run on macOS, Linux and Windows; it installs the languages, tools and dependencies the repo needs into the person's own folders (no sudo, no admin rights, no licence accepted for them); it works for a teammate who has neither Buildstrata nor Claude Code; it is safe to run again; and `make` targets and the Windows form cannot drift apart.

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| A. A committed mise launcher (`bin/mise`, `bin/mise.cmd`) plus mise tasks; `./setup` and `.\setup.cmd` wrap `mise run setup` | `mise generate install-script --write ./bin/mise --windows` writes a POSIX launcher and a Windows `.cmd` launcher that download a pinned mise, check it against SHA-256 sums embedded for that version, and need no admin rights ([mise docs](https://mise.jdx.dev/cli/generate/install-script.html), seen 2026-12-27; generated and read locally, mise 2026.12.19). The `.cmd` launcher uses `curl` and `certutil`, both in Windows 10 1803 and later. `.cmd` files are not subject to PowerShell's execution policy ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies)). mise installs languages and tools from one config and runs tasks on every OS | MIT | Yes: release 2026.12.19 on 2026-12-26 |
| B. `setup.sh` plus `setup.ps1`, each running the vendors' installers | No extra tool; two scripts per stack to keep in step; PowerShell blocks `.ps1` by default | n/a | n/a |
| C. just or Task as the runner | Cross-platform runners, but they must be installed first and do not install languages ([just](https://github.com/casey/just), [Task](https://taskfile.dev/docs/installation)) | CC0 / MIT | Yes |
| D. GNU make on Windows (winget) | Must be installed first; the recipes still need a Unix shell | GPL | Yes |
| E. WSL only | `wsl --install` needs admin rights and a restart ([Microsoft](https://learn.microsoft.com/en-us/windows/wsl/install)) | n/a | Yes |
| F. Dev containers | Docker first; does not suit mobile work | n/a | Yes |

## Findings

- A new Mac has no `make` or `git` until the Xcode Command Line Tools are installed ([mise bootstrap notes](https://mise.jdx.dev/bootstrap/command-line-tools.html), seen 2026-12-27); `make` is an optional package on Ubuntu. So `make setup` cannot be the only entry point, on any system.
- The generated `bin/mise` (567 lines) carries the SHA-256 of every 2026.12.19 release archive (macOS x64/arm64, Linux x64/arm64/armv7, glibc and musl) and checks the download with `shasum` or `sha256sum` before use; `bin/mise.cmd` (118 lines) does the same for Windows with `certutil`. Generated locally on 2026-12-27 from the pinned mise, installed through its release `install.sh` checked against sha256 `109589f6…048ad`.
- With `--localize`, mise keeps its data in the project (`.mise/`), so it never touches the person's shell or their own version manager. Without it, data goes to the mise data folder in the person's home.
- Issue #84 (2026-12-27): on Linux, mise ran with an empty home folder, a Makefile target handed over to a mise task, and `mise install` installed Flutter 3.50.4 with Dart 3.14.4 (1.5 GB).
- Some things only the person can do: Docker Desktop (licence terms; paid for larger companies, [Docker](https://docs.docker.com/desktop/setup/install/windows-install/)), Docker Engine on Linux (root), Xcode and the Command Line Tools (system dialog, `sudo`), Android SDK licences (`flutter doctor --android-licenses`, [Flutter](https://docs.flutter.dev/platform-integration/android/setup)), Git for Windows, Microsoft C++ Build Tools for Rust on Windows, sign-ins.
- Strict Windows application-control policies can block the downloaded mise ([mise troubleshooting](https://mise.jdx.dev/troubleshooting.html#windows-problems)).

## Not verified

- The launchers on Windows 11 and on a clean macOS: not run here. The `.cmd` launcher was read, not executed.
- Every stack's tools through mise on all three systems: only Flutter on Linux (#84) and mise itself on macOS arm64 (here) were run.
- First-run size beyond Flutter: assumed large (mise binary plus each language).

## Recommendation

Option A, as #84 recommends. The deciding needs: one command on every system without make, WSL or admin rights (only A and B; B doubles the scripts per stack and meets PowerShell's block); it installs languages too (A, not C or D); a teammate without Buildstrata gets it (A, B, not "Buildstrata installs during bootstrap"); checksums on the one download it adds (A's launchers embed them). Runner-up: B, which lost on maintenance (two scripts per stack) and the PowerShell policy.

For #84's open question (I11 = asdf or None): keep the launcher whatever I11 says, without `--localize` (one copy of each tool in the mise data folder, shared by every project; a project-local copy would repeat Flutter's 1.5 GB per project) and without shell activation. Nothing edits the person's shell files, so their own version manager keeps working outside the project; inside it, `make` and the tasks run the pinned tools through mise. The vendor installers of ADR 0024 stay as the install skill's path and as the check after setup.
