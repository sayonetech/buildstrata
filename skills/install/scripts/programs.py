#!/usr/bin/env python3
"""The programs a project needs on this machine (uv, Node.js, pnpm, Go, Rust, Lefthook, Docker...): which are
missing or too old, and installing them after the person said yes once (ADR 0024,
docs/research/2026-12-27-toolchain-install.md).

  programs.py --profile project-profile.yaml            the plan, as text (nothing changes)
  programs.py --profile project-profile.yaml --json     the plan, as JSON, for the skill to show and ask
  programs.py --profile project-profile.yaml --install --yes
                                                        install what the plan can run, then check again

`--tools-json <repo>/.buildstrata/tools.json` (repeatable) reads a generated repo's own list instead of the profile.

What runs comes only from this plugin's data/repo-tools.yaml (`setup`), never from a repo or a profile: pinned,
user-level installers with no sudo. What needs sudo, a licence or a GUI (Docker, Java on Linux...) is listed for the
person, never run. With I11 = mise, mise is the one path: it is installed first when missing, then
`mise use -g <tool>@<version>`. `--install` refuses to run without `--yes`, which the skill passes only after the
person chose to install. Exit codes: 0 nothing missing or all installed, 1 something is still missing, 2 bad input.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN / "skills" / "bootstrap" / "scripts"))
from repo_tools import INSTALL_DIRS  # noqa: E402 (the shared list; needs the path above)

MISE_SCRIPT = {
    "script": "https://github.com/jdx/mise/releases/download/v2026.12.19/install.sh",
    "sha256": "109589f6d90f6a9c33f2dd36bf84c12a85daddcb809cbf0b478b2a3eebe048ad",
    "env": {"MISE_VERSION": "v2026.12.19"},
}
MISE_INSTALL = {"macos": MISE_SCRIPT, "linux": MISE_SCRIPT, "windows": "winget install --id jdx.mise -e"}
HOME = Path.home()
# where the installers above put programs; checked after an install, since the shell's PATH is not updated yet
EXTRA_PATH = [HOME / d for d in INSTALL_DIRS]
# never change the person's shell files: one line in the report says what to add instead
QUIET_ENV = {"UV_NO_MODIFY_PATH": "1", "PNPM_NO_MODIFY_PATH": "1", "PROFILE": "/dev/null", "MISE_YES": "1"}


def os_key() -> str:
    return {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")


def version_of(text: str) -> tuple[int, ...] | None:
    found = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(g) for g in found.groups() if g is not None) if found else None


def parse(text: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", str(text)))


def fits(have: tuple[int, ...], floors: list[tuple[int, ...]]) -> bool:
    """The packs' rule: at least a floor of the same major version, or a newer major than every floor."""
    return any(have[0] == f[0] and have >= f for f in floors) or have[0] > max(f[0] for f in floors)


def node_version(path: str) -> tuple[int, ...] | None:
    """The version of the `node` that PATH `path` finds first, or None."""
    exe = shutil.which("node", path=path)
    if not exe:
        return None
    # from an empty folder, like check(): a shim (mise's, first on the search path) must not read a repo's tool
    # config from the current folder and act on it
    with tempfile.TemporaryDirectory() as empty:
        try:
            out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10, cwd=empty, stdin=subprocess.DEVNULL).stdout
        except (OSError, subprocess.SubprocessError):
            return None
    return version_of(out)


def search_path() -> str:
    nvm = sorted((HOME / ".nvm" / "versions" / "node").glob("v*/bin"), key=lambda p: parse(p.parent.name))
    extra = [str(p) for p in [*EXTRA_PATH, *nvm[-1:]] if p.is_dir()]
    # the person's own PATH first: what their terminal runs is what counts; the install folders only find what
    # was installed but is not on PATH yet
    path = os.environ.get("PATH", "")
    shims = HOME / ".local/share/mise/shims"
    if shims.is_dir() and any(shims.iterdir()):
        # #102: a tool installed with mise (the programs step's Java 25) was hidden by an older one on PATH, such as
        # macOS's Java 21. A shim exists only for what was installed with mise on purpose, and it follows each
        # repo's mise.toml, so the shims go first.
        path = os.pathsep.join([str(shims), *[p for p in path.split(os.pathsep) if p and p != str(shims)]])
        extra = [e for e in extra if e != str(shims)]
    newest = nvm[-1] if nvm and nvm[-1].is_dir() else None
    if newest is not None:
        have = node_version(path)
        if have is None or have < parse(newest.parent.name):
            # #98: an older Node earlier on PATH (a system or Homebrew one) hid a newer one nvm installed; a pack's
            # floor is met by the newest, so that one goes first
            return os.pathsep.join([str(newest), path, *[e for e in extra if e != str(newest)]])
    return os.pathsep.join([path, *extra])


def check(tool: dict, path: str) -> tuple[str, str]:
    """('ok' | 'missing' | 'old', what was seen), running the tool's check from an empty folder (a repo's
    go.mod or packageManager line could otherwise make the check download another toolchain)."""
    exe = shutil.which(tool["check"][0], path=path)
    if not exe:
        return "missing", "not installed"
    with tempfile.TemporaryDirectory() as empty:
        try:
            p = subprocess.run(
                [exe, *tool["check"][1:]],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=empty,
                stdin=subprocess.DEVNULL,
                env={**os.environ, "PATH": path},
            )
        except (OSError, subprocess.SubprocessError):
            return "missing", "could not run"
    have = version_of((p.stdout or "") + "\n" + (p.stderr or ""))
    floor = tool.get("floor") or []
    if not floor or tool.get("floor_is"):
        return "ok", ".".join(map(str, have)) if have else "installed"
    if have is None:
        return "ok", "installed (no version printed)"
    shown = ".".join(map(str, have))
    return ("ok", shown) if fits(have, [parse(f) for f in floor]) else ("old", shown)


def wanted_from_profile(profile_path: Path) -> tuple[list[dict], dict]:
    import generate
    import repo_tools
    import yaml
    from questionnaire import confirmed_answers

    profile = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
    packs = generate.load_stack_packs(PLUGIN, profile_path.resolve().parent)  # with the packs made for this project
    answers = confirmed_answers(profile)
    found: dict[tuple, dict] = {}
    for repo in profile.get("repos") or []:
        if isinstance(repo, dict) and repo.get("kind"):
            values = generate.tool_answers(repo, profile, PLUGIN, packs)  # with the infra starter's, as generate
            for t in repo_tools.tools_for(generate.packs_of(repo, profile, packs), values):
                found.setdefault((t["id"], tuple(t["floor"])), t)
    return list(found.values()), answers


def wanted_from_json(paths: list[Path]) -> list[dict]:
    import repo_tools

    known = repo_tools.load()["tools"]
    found: dict[tuple, dict] = {}
    for path in paths:
        for t in json.loads(path.read_text(encoding="utf-8")).get("tools", []):
            spec = known.get(t.get("id")) if isinstance(t, dict) else None
            floor = [f for f in t.get("floor") or [] if isinstance(f, str) and re.fullmatch(r"[0-9.]+", f)]
            if spec:  # what runs comes from our data, never from the repo's file
                found.setdefault((t["id"], tuple(floor)), {**spec, "id": t["id"], "floor": floor, "for": "setup"})
    return list(found.values())


def plan(tools: list[dict], mise: bool) -> dict:
    import repo_tools

    data = repo_tools.load()["tools"]
    key, path = os_key(), search_path()
    steps: list[dict] = []
    for t in tools:
        status, seen = check(t, path)
        if status == "ok":
            continue
        step = {"id": t["id"], "name": t["name"], "status": status, "seen": seen, "need": " or ".join(t.get("floor") or []) or "any"}
        cmd, person = repo_tools.setup_command(t["id"], t.get("floor") or [], key, mise, {"tools": data})
        if cmd:
            step["command"] = cmd
        else:
            step["person"] = person or t.get("install", "")
        steps.append(step)
    needs_mise = mise and any("command" in s for s in steps) and not shutil.which("mise", path=path)
    return {"os": key, "mise": mise, "install_mise": MISE_INSTALL[key] if needs_mise else "", "steps": steps}


def shown(cmd) -> str:
    """How a command reads in the plan: a script shows its pinned URL and hash, so the person sees what runs."""
    if isinstance(cmd, dict):
        env = " ".join(f"{k}={v}" for k, v in (cmd.get("env") or {}).items())
        what = "unpack" if "archive" in cmd else "sh it"
        url = cmd.get("script") or cmd.get("archive")
        text = f"download {url} (sha256 {cmd['sha256'][:12]}…), then {env + ' ' if env else ''}{what} {cmd.get('args', '')}"
        return text.rstrip() + (f", then {cmd['then']}" if cmd.get("then") else "")
    return cmd


def runnable(cmd, os_name: str) -> str:
    """The command as a line the person can paste (repo_tools.shell_line: a download is checked before use)."""
    import repo_tools

    return repo_tools.shell_line(cmd, os_name)


def run_one(cmd, env: dict, windows: bool) -> int:
    """A plain command runs in the shell. A script is downloaded, checked against its pinned hash and only then run:
    never a download piped straight into a shell (scripts/build_install_set.py refuses those for the same reason)."""
    shell = ["powershell", "-NoProfile", "-Command"] if windows else ["sh", "-c"]
    # every install runs from an empty folder: with MISE_YES set, a mise shim run inside a repo could otherwise
    # trust and act on that repo's mise.toml
    with tempfile.TemporaryDirectory() as neutral:
        if isinstance(cmd, dict) and "archive" in cmd:  # unpacked under the home folder; the line checks the hash first
            line = runnable(cmd, os_key())
            return subprocess.run(["sh", "-c", line], env=env, stdin=subprocess.DEVNULL, check=False, cwd=neutral).returncode
        if not isinstance(cmd, dict):
            return subprocess.run([*shell, cmd], env=env, stdin=subprocess.DEVNULL, check=False, cwd=neutral).returncode
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "install.sh"
        try:
            with urllib.request.urlopen(cmd["script"], timeout=120) as r:  # noqa: S310 (https URLs from our data)
                body = r.read()
        except OSError as e:
            print(f"   could not download {cmd['script']}: {e}", file=sys.stderr)
            return 1
        if hashlib.sha256(body).hexdigest() != cmd["sha256"]:
            print(f"   {cmd['script']} is not the file Buildstrata checked (sha256 differs); not run", file=sys.stderr)
            return 1
        script.write_bytes(body)
        run_env = {**env, **{k: str(v) for k, v in (cmd.get("env") or {}).items()}}
        line = f'sh "{script}" {cmd.get("args", "")}'
        code = subprocess.run(["sh", "-c", line], env=run_env, stdin=subprocess.DEVNULL, check=False, cwd=tmp).returncode
        if code == 0 and cmd.get("then"):
            code = subprocess.run(["sh", "-c", cmd["then"]], env=env, stdin=subprocess.DEVNULL, check=False, cwd=tmp).returncode
    return code


def hidden(tools: list[dict]) -> list[str]:
    """#105: a tool this step installed fits, but the person's own PATH finds an older copy first (an earlier
    Flutter in ~/.flutter answered `flutter`), so a new terminal alone runs the old one. One line per such tool."""
    own = os.environ.get("PATH", "")
    out = []
    for tool in tools:
        status, seen = check(tool, own)
        if status != "old" or check(tool, search_path())[0] != "ok":
            continue
        exe = shutil.which(tool["check"][0], path=own)
        out.append(
            f"☐ {tool['name']}: your terminal still runs {exe} ({seen}). Put ~/.local/share/mise/shims before it on"
            ' PATH (or add `eval "$(mise activate zsh)"` to ~/.zshrc, bash: ~/.bashrc), or remove the old copy.'
        )
    return out


def install(p: dict) -> list[dict]:
    """Run the plan's commands in order (mise first). Each command is fixed data from data/repo-tools.yaml."""
    env = {**os.environ, **QUIET_ENV}
    results = []
    commands = [("mise", p["install_mise"])] if p["install_mise"] else []
    commands += [(s["id"], s["command"]) for s in p["steps"] if "command" in s]
    for tool, cmd in commands:
        print(f"→ {tool}: {shown(cmd)}", flush=True)
        env["PATH"] = search_path()  # what the previous installer added (mise before mise use)
        results.append({"id": tool, "command": shown(cmd), "exit": run_one(cmd, env, p["os"] == "windows")})
    return results


def render(p: dict) -> str:
    if not p["steps"]:
        return "✅ Every program the project needs is installed."
    out = ["Programs the project needs:"]
    for s in p["steps"]:
        what = "not installed" if s["status"] == "missing" else f"version {s['seen']}, needs {s['need']}"
        how = f"\n      runs: {shown(s['command'])}" if "command" in s else f"\n      ☐ yours: {s['person']}"
        out.append(f"  {'❌' if s['status'] == 'missing' else '🟠'} {s['name']}: {what}{how}")
    if p["install_mise"]:
        out.insert(1, f"  mise first (I11): {shown(p['install_mise'])}")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--profile", type=Path)
    ap.add_argument("--tools-json", type=Path, action="append", default=[])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--commands", action="store_true", help="print each install command as a line to paste; install nothing")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--yes", action="store_true", help="the person chose to install (the skill asked them)")
    a = ap.parse_args(argv)
    if a.install and not a.yes:
        print("programs.py: --install needs --yes, given only after the person chose to install.", file=sys.stderr)
        return 2
    try:
        if a.profile:
            tools, answers = wanted_from_profile(a.profile)
        elif a.tools_json:
            tools, answers = wanted_from_json(a.tools_json), {}
        else:
            print("programs.py: give --profile or --tools-json", file=sys.stderr)
            return 2
    except Exception as e:  # noqa: BLE001  (a profile mid-way, or no PyYAML: say so, never guess)
        print(f"programs.py: could not work out the programs ({type(e).__name__}: {e})", file=sys.stderr)
        return 2
    mise = str((answers.get("I11") or {}).get("value") or "").startswith("mise")
    p = plan(tools, mise)
    if a.commands:
        lines = [runnable(p["install_mise"], p["os"])] if p["install_mise"] else []
        lines += [runnable(s["command"], p["os"]) for s in p["steps"] if "command" in s]
        lines += [f"# yours: {s['person']}" for s in p["steps"] if "person" in s]
        print("\n".join(lines) if lines else "# nothing to install")
        return 0 if not p["steps"] else 1
    if a.install:
        p["installed"] = install(p)
        p["after"] = plan(tools, mise)["steps"]
        p["new_terminal"] = True
    if a.json:
        print(json.dumps(p))
    else:
        print(render(p))
        if a.install:
            left = p["after"]
            print("\nAfter installing:\n" + (render({**p, "steps": left, "install_mise": ""}) if left else "✅ All installed."))
            print(
                "☐ Open a new terminal (or add ~/.local/bin, ~/.cargo/bin and, with mise, `mise activate` to your"
                " shell) so they are on PATH."
            )
            for line in hidden(tools):
                print(line)
    remaining = p.get("after", p["steps"])
    return 0 if not remaining else 1


if __name__ == "__main__":
    sys.exit(main())
