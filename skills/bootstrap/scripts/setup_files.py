"""One setup command on every system (ADR 0027, #84): the files generate.py writes for it into each repo.

- `bin/mise`, `bin/mise.cmd`: the launchers `mise generate install-script` wrote at Buildstrata's mise pin
  (templates/mise-launcher/bin, refreshed by scripts/pin-mise-launcher.sh). Each downloads that mise once, checks it
  against the SHA-256 it carries, and runs it. No admin rights; nothing changes the person's shell.
- `setup` (macOS, Linux, WSL) and `setup.cmd` (Windows): `bin/mise install`, then `bin/mise run setup`.
- `mise.toml`: the tools the repo pins (the same list as scripts/check-tools.sh, from data/repo-tools.yaml's
  `setup.mise`) and one task per command, from the same pack commands as the Makefile, so the two cannot drift
  (tests/bootstrap/test_setup_files.py checks them). On Windows a task runs in cmd: `./mvnw` becomes `mvnw.cmd`
  and `bin/rails` becomes `ruby bin/rails`.
"""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import repo_tools
import run_local

MISE_VERSION = "2026.12.19"  # scripts/pin-mise-launcher.sh writes the launchers for this version
TASKS = run_local.TARGETS  # the commands, in the Makefile's order
ABOUT_ONE = {
    "install": "Install the dependencies",
    "dev": "Run the app",
    "test": "Run the tests",
    "lint": "Lint the code",
    "format": "Format the code",
    "typecheck": "Type-check the code",
    "build": "Build for production",
    "e2e": "Run the end-to-end tests",
    "migrate": "Apply the database migrations",
    "migration": "Create a migration from model changes",
    "seed": "Load the seed data (safe to run twice)",
    "shell": "Open a shell with the app loaded",
}


def _toml(value: str) -> str:
    return json.dumps(value)  # a TOML basic string takes JSON's escapes


def windows_form(argv: list[str]) -> str:
    """The command as cmd runs it: the Maven wrapper's .cmd, and Ruby's binstubs through ruby."""
    if not argv:
        return ""
    first, rest = argv[0], argv[1:]
    if first == "./mvnw":
        return shlex.join(["mvnw.cmd", *rest])
    if first.startswith("bin/"):
        return shlex.join(["ruby", first, *rest])
    if first == "./gradlew":
        return shlex.join(["gradlew.bat", *rest])
    return shlex.join(argv)


def tool_pins(tools: list[dict], data: dict | None = None) -> dict[str, str]:
    """{mise tool: version} for every tool with a mise form, at the version check-tools.sh would install."""
    data = data or repo_tools.load()
    out: dict[str, str] = {}
    for t in tools:
        cmd, _ = repo_tools.setup_command(t["id"], t.get("floor") or [], "linux", True, data)
        if isinstance(cmd, str) and cmd.startswith("mise use -g "):
            name, _, version = cmd[len("mise use -g ") :].partition("@")
            version = version or "latest"
            # two apps can need different versions of one tool: the repo gets the highest
            if name not in out or repo_tools.version_key(version) > repo_tools.version_key(out[name]):
                out[name] = version
    return out


def commands_of(served: list[tuple[dict, str]], answers: dict) -> list[tuple[str, str, dict[str, list[str]]]]:
    """[(task prefix, folder, {command: argv})] for each app: one with no prefix in a repo of one app."""
    out = []
    several = len(served) > 1 or any(prefix for _, prefix in served)
    for pack, prefix in served:
        names = run_local.app_commands(pack, answers)
        argvs = {n: list(pack["commands"][n]) for n in TASKS if n in names}
        kind = run_local._name(prefix.split("/")[1]) if several and prefix else ""
        out.append((kind, prefix.rstrip("/"), argvs))
    return out


def mise_toml(
    slug: str,
    served: list[tuple[dict, str]],
    answers: dict,
    tools: list[dict],
    data: dict | None = None,
    coverage: bool = False,
) -> str:
    """`coverage`: the repo has a coverage gate, so the Makefile has `make coverage` and mise gets the same task."""
    lefthook = str((answers.get("I9") or {}).get("value") or "").startswith("Lefthook")
    apps = commands_of(served, answers)
    lines = [
        f"# {slug}: the tools this repo pins and its commands, the same on every system.",
        "# Set up: ./setup (macOS, Linux, WSL) or .\\setup.cmd (Windows). Then run a command with bin/mise run <name>",
        "# (Windows: bin\\mise run <name>), or make <name> where make is installed: both run the same commands.",
        "# bin/mise downloads this mise version once, checked against its SHA-256; nothing changes your shell.",
        f'min_version = "{MISE_VERSION}"',
        "",
        "[tools]",
    ]
    pins = tool_pins(tools, data)
    for pack, _ in served:  # a pack made for this project lists its own tools (ADR 0047)
        for name, version in (pack["toolchain"].get("tools") or {}).items():
            pins[name] = max(pins.get(name, version), version, key=repo_tools.version_key)  # as tool_pins does
    lines += [f"{_toml(name)} = {_toml(version)}" for name, version in pins.items()] or [
        "# none: this repo's programs are not installed through mise"
    ]
    # setup: dependencies, .env from .env.example (never overwritten), git hooks, then the checks
    posix, windows = [], []
    for _kind, folder, argvs in apps:
        where = f"cd {shlex.quote(folder)} && " if folder else ""
        where_win = f'cd /d "{folder}" && ' if folder else ""
        if argvs.get("install"):
            pack = next(p for p, pr in served if pr.rstrip("/") == folder)
            manifest, absent = run_local.manifest_of(pack), run_local.unfinished(pack, folder)
            if manifest:
                at = f"{folder}/{manifest}" if folder else manifest
                missing = f"echo '{absent[1] if absent else f'No {at}, so no dependencies to install'}'"
                posix.append(f"if [ -f {at} ]; then ({where}{shlex.join(argvs['install'])}); else {missing}; fi")
                windows.append(
                    f'if exist "{at.replace("/", chr(92))}" ({where_win}{windows_form(argvs["install"])})'
                    + (f" else (echo {absent[1]})" if absent else "")
                )
            else:
                posix.append(shlex.join(argvs["install"]))
                windows.append(windows_form(argvs["install"]))
        env = f"{folder}/.env" if folder else ".env"
        posix.append(f"[ -f {env} ] || [ ! -f {env}.example ] || {{ cp {env}.example {env} && echo 'Created {env} from {env}.example'; }}")
        wenv = env.replace("/", "\\")
        windows.append(f'if not exist "{wenv}" if exist "{wenv}.example" copy "{wenv}.example" "{wenv}"')
    if lefthook:
        posix.append("lefthook install")
        windows.append("lefthook install")
    posix.append("sh scripts/check-tools.sh")
    windows.append("echo Set up. Docker, Xcode, the Android SDK licences and sign-ins are yours to do: see README.md, Run it locally.")
    lines += [
        "",
        "[tasks.setup]",
        'description = "Install the dependencies, create .env, install the git hooks, then check the programs"',
        "run = [",
        *[f"  {_toml(c)}," for c in posix],
        "]",
        "run_windows = [",
        *[f"  {_toml(c)}," for c in windows],
        "]",
    ]
    for name in TASKS:
        having = [(kind, folder, argvs[name]) for kind, folder, argvs in apps if name in argvs]
        if not having:
            continue
        if len(apps) == 1 and not apps[0][0]:
            _, folder, argv = having[0]
            lines += ["", f"[tasks.{name}]", f"description = {_toml(ABOUT_ONE[name])}"]
            lines += [f"run = {_toml(shlex.join(argv))}"]
            if windows_form(argv) != shlex.join(argv):
                lines += [f"run_windows = {_toml(windows_form(argv))}"]
            continue
        for kind, folder, argv in having:
            lines += ["", f'[tasks."{kind}:{name}"]', f"description = {_toml(f'{folder}: ' + ABOUT_ONE[name])}", f'dir = "{folder}"']
            if absent := run_local.unfinished(next(p for p, pr in served if pr.rstrip("/") == folder), folder):
                # one app not created yet must not fail the others' task (#122)
                lines += [f"run = {_toml(f'if [ -f {absent[0]} ]; then {shlex.join(argv)}; else echo {shlex.quote(absent[1])}; fi')}"]
                there = absent[0].replace("/", "\\")  # cmd.exe reads / as the start of a switch
                windows_run = f'if exist "{there}" ({windows_form(argv)}) else (echo {absent[1]})'
                lines += [f"run_windows = {_toml(windows_run)}"]
                continue
            lines += [f"run = {_toml(shlex.join(argv))}"]
            if windows_form(argv) != shlex.join(argv):
                lines += [f"run_windows = {_toml(windows_form(argv))}"]
        if name in run_local.SINGLE and len(having) > 1:
            continue
        deps = ", ".join(_toml(f"{k}:{name}") for k, _, _ in having)
        lines += ["", f"[tasks.{name}]", f"description = {_toml(run_local.ABOUT[name])}", f"depends = [{deps}]"]
    if coverage and len(apps) == 1 and not apps[0][0] and served[0][0].get("coverage"):
        # #105: `make coverage` had no mise task, though the README says every command runs without make too
        argv = list(served[0][0]["coverage"]["run"])
        gate = "scripts/check-coverage.py"
        lines += ["", "[tasks.coverage]", 'description = "Run the tests with coverage and fail below the target, as CI does"']
        lines += [f"run = [{_toml(shlex.join(argv))}, {_toml(f'python3 -I {gate}')}]"]
        lines += [f"run_windows = [{_toml(windows_form(argv))}, {_toml(f'python -I {gate}')}]"]
    return "\n".join(lines) + "\n"


SETUP_SH = """#!/bin/sh
# Sets up this repo on macOS, Linux or WSL: installs mise (pinned, checked against its SHA-256, into your home folder),
# the tools in mise.toml, and the dependencies, then checks the programs. Safe to run again. No sudo, no admin rights.
# Windows: run .\\setup.cmd instead.
set -eu
cd "$(dirname "$0")"
echo "Installing the tools pinned in mise.toml (the first run downloads them; later runs are quick)."
./bin/mise install
./bin/mise run setup
"""

SETUP_CMD = """@echo off
rem Sets up this repo on Windows: installs mise (pinned, checked against its SHA-256, into your user folder), the
rem tools in mise.toml, and the dependencies. Safe to run again. No admin rights. Run it from PowerShell or
rem Command Prompt: .\\setup.cmd
setlocal
cd /d "%~dp0"
echo Installing the tools pinned in mise.toml (the first run downloads them; later runs are quick).
call "%~dp0bin\\mise.cmd" install || exit /b 1
call "%~dp0bin\\mise.cmd" run setup || exit /b 1
"""


LAUNCHERS = Path(__file__).resolve().parents[3] / "templates" / "mise-launcher" / "bin"
# where each launcher comes from, for the repo's third-party notices (notices.py, #114)
LAUNCHER_SOURCE = {"bin/mise": "templates/mise-launcher/bin/mise", "bin/mise.cmd": "templates/mise-launcher/bin/mise.cmd"}


def crlf(text: str) -> str:
    """Windows line endings, as the generated .gitattributes checks a .cmd file out (cmd mis-reads labels in LF files)."""
    return text.replace("\r\n", "\n").replace("\n", "\r\n")


def files(
    slug: str,
    served: list[tuple[dict, str]],
    answers: dict,
    tools: list[dict],
    data: dict | None = None,
    coverage: bool = False,
) -> list[tuple[str, str, int]]:
    """(path, content, mode) of each file this module writes into a repo."""
    return [
        ("bin/mise", (LAUNCHERS / "mise").read_text(encoding="utf-8"), 0o755),
        ("bin/mise.cmd", crlf((LAUNCHERS / "mise.cmd").read_text(encoding="utf-8")), 0o644),
        ("setup", SETUP_SH, 0o755),
        ("setup.cmd", crlf(SETUP_CMD), 0o644),
        ("mise.toml", mise_toml(slug, served, answers, tools, data, coverage), 0o644),
    ]
