"""The programs a generated repo needs, from data/repo-tools.yaml (#48, #56).

generate.py writes two files into each repo from one list, so the two checks cannot drift apart:
- `.buildstrata/tools.json`: every tool, with what it is for, the version the repo needs and how to install it.
  `buildstrata:doctor --profile` reads it and compares versions.
- `scripts/check-tools.sh`: `make setup` runs it first. It checks that each tool setup needs is on PATH and, when
  one is missing, prints each missing one with the version and how to install it, then stops setup.
"""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

import yaml
from conditions import evaluate

DATA = Path(__file__).resolve().parents[3] / "data" / "repo-tools.yaml"
SETUP = "setup"
# where the installers put programs, under the home folder: a shell started before the install does not have them
# on PATH yet, so the checks after an install look here too (never the person's shell files)
INSTALL_DIRS = [".local/bin", ".cargo/bin", ".local/share/mise/shims", ".local/share/pnpm", "Library/pnpm"]
OSES = ("macos", "linux")  # `make setup` runs in a POSIX shell; Windows uses programs.py through the install skill


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def pin_for(pin: str, floor: list[str]) -> str:
    """`pin`, or the floor entry to install instead when `pin` is below what the floor allows: a pack made for one
    project can need a newer version than the tested packs share (#119)."""
    same = [f for f in floor if version_key(f)[:1] == version_key(pin)[:1]]
    if same:
        return max(pin, same[0], key=version_key)
    return floor[0] if floor and version_key(pin) < max(map(version_key, floor)) else pin


def setup_command(tool_id: str, floor: list[str], os_name: str, mise: bool, data: dict | None = None):
    """(command, person step) for installing `tool_id` on `os_name`, from data/repo-tools.yaml's `setup`: the mise
    form when the repo uses mise, else the OS form, else the step only the person can do. A command is a plain
    string or a dict for a download checked against its hash ({script|archive, sha256, ...})."""
    spec = (data or load())["tools"].get(tool_id, {})
    setup = spec.get("setup") or {}
    newest = (floor or [""])[-1]  # the newest floor: pnpm's is its exact version
    pin = str(setup.get("pin") or newest)
    if setup.get("pin") and not spec.get("floor_is"):  # a floor that is another program's says nothing about this one
        pin = pin_for(pin, [str(f) for f in floor or []])

    def fill(value):
        if isinstance(value, dict):
            return {k: fill(v) for k, v in value.items()}
        if isinstance(value, list):
            return [fill(v) for v in value]
        return str(value).replace("{pin}", pin).replace("{version}", newest)

    if mise and setup.get("mise"):
        return f"mise use -g {fill(setup['mise'])}", None
    if setup.get(os_name):
        return fill(setup[os_name]), None
    return None, fill((setup.get("person") or {}).get(os_name) or spec.get("install", ""))


def install_line(tool_id: str, floor: list[str], os_name: str, mise: bool, data: dict) -> str:
    """The line check-tools.sh runs to install `tool_id`, or "" when only the person can. A repo that uses mise
    installs through it when mise is there, and otherwise through the vendor's pinned installer."""
    cmd, _ = setup_command(tool_id, floor, os_name, mise, data)
    if not cmd:
        return ""
    vendor, _ = setup_command(tool_id, floor, os_name, False, data)
    if mise and vendor and vendor != cmd:
        return f"if command -v mise >/dev/null 2>&1; then {cmd}; else {shell_line(vendor, os_name)}; fi"
    return shell_line(cmd, os_name)


def shell_line(cmd, os_name: str) -> str:
    """The command as one line of sh. A download is saved to a file, checked against its pinned hash and used only
    when the check passes (never piped into a shell): a `script` is run with sh; an `archive` is unpacked into a
    folder under the home folder and the programs it lists under `links` are linked into ~/.local/bin."""
    if not isinstance(cmd, dict):
        return cmd
    url = cmd.get("script") or cmd["archive"]
    name = url.rsplit("/", 1)[-1] or "download"
    verify = "shasum -a 256 -c" if os_name == "macos" else "sha256sum -c"
    # a private folder (mktemp -d, mode 700): no one else can put a file there or swap it after the hash check
    line = f'd=$(mktemp -d) && f="$d/{name}" && curl -fsSL -o "$f" {shlex.quote(url)} && echo "{cmd["sha256"]}  $f" | {verify} -'
    if cmd.get("script"):
        env = "".join(f"{k}={shlex.quote(str(v))} " for k, v in (cmd.get("env") or {}).items())
        line = f'{line} && {env}sh "$f" {cmd.get("args", "")}'.rstrip()
    else:
        into = f'"$HOME/{cmd["into"]}"'
        line += f' && rm -rf {into} && mkdir -p {into} "$HOME/.local/bin" && tar -xf "$f" -C {into}'
        line += "".join(f' && ln -sf {into}/{shlex.quote(link)} "$HOME/.local/bin/"' for link in cmd.get("links", []))
    return line + (f" && {cmd['then']}" if cmd.get("then") else "")


def load(path: Path = DATA) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _entry(data: dict, tool_id: str, needed_for: str, floor: list[str] | None = None, part: str = "") -> dict:
    """`floor` is the pack's toolchain.floor (the same major and at least that, or a newer major), or [the exact
    version] for pnpm."""
    tool = data["tools"][tool_id]
    version = " or ".join(floor or [])
    return {
        "id": tool_id,
        "name": tool["name"],
        "check": list(tool["check"]),
        "floor": list(floor or []),
        "floor_is": tool.get("floor_is", ""),
        "for": needed_for,
        "part": part,
        "install": tool["install"].replace("{version}", version) if version else tool["install"].replace(" {version}", ""),
    }


def tools_for(packs: list[tuple[dict, str]], answers: dict, data: dict | None = None, coverage: bool = False) -> list[dict]:
    """The tools a repo needs: its packs' toolchains (for setup), their extra tools, and those its answers call for.
    `packs` is generate.packs_of's list of (pack, prefix). The same tool twice (two node-pnpm parts) is listed once.
    A pack's extra tool marked `if: coverage` is listed only when the repo has a coverage gate (`coverage`)."""
    data = data or load()
    out: list[dict] = []
    for pack, prefix in packs:
        toolchain = pack["toolchain"]
        part = prefix.rstrip("/")
        for i, tool_id in enumerate(data["toolchains"].get(toolchain["name"], [])):
            floor = [toolchain["pnpm"]] if tool_id == "pnpm" else (toolchain["floor"] if i == 0 else [])
            out.append(_entry(data, tool_id, SETUP, floor, part))
        for extra in (data.get("packs") or {}).get(pack["id"], []):
            if extra.get("if") == "coverage" and not coverage:
                continue
            out.append(_entry(data, extra["tool"], extra["for"], part=part))
    for extra in data.get("answers") or []:
        if evaluate(extra["when"], answers):
            out.append(_entry(data, extra["tool"], extra["for"]))
    unique: dict[tuple, dict] = {}
    for t in out:
        key = (t["id"], tuple(t["floor"]))
        if key not in unique:
            unique[key] = t
        elif t["for"] == SETUP:  # one entry per tool; if setup needs it, it is listed as setup's
            unique[key] = {**unique[key], "for": SETUP}
    return list(unique.values())


def tools_json(tools: list[dict]) -> str:
    return json.dumps({"tools": tools}, indent=2) + "\n"


def check_script(tools: list[dict], mise: bool = False, data: dict | None = None) -> str:
    """A POSIX sh script that `make setup` runs first. It checks that each tool setup needs is installed and at
    least the repo's floor, naming each one that is not. A floor holds a minimum per major version: the found version
    passes when it is at least the floor of its own major, or its major is above every floor's (as stackpack.py
    checks it). Then it offers to install them, once, after a yes (or `make setup YES=1`), with the same pinned,
    hash-checked commands as Buildstrata's install skill (ADR 0024), and checks again."""
    data = data or load()
    dirs = ":".join(f"$HOME/{d}" for d in INSTALL_DIRS)
    lines = [
        "#!/bin/sh",
        "# shellcheck disable=SC2016  # the install commands are single-quoted on purpose: they run later, as written",
        "# Written by Buildstrata from .buildstrata/tools.json: `make setup` runs it first.",
        "# It checks that each program setup needs is installed and new enough, names every one that is not, and offers",
        "# to install them (pinned versions, no sudo, downloads checked against their hash). `make setup YES=1` says yes.",
        f'PATH="$PATH:{dirs}"  # where the installers put programs, for a shell started before they did',
        'case "$(uname -s)" in Darwin) os=macos ;; *) os=linux ;; esac',
        "tmp=$(mktemp -d) || exit 1  # private (mode 700): what it lists here is what it runs",
        "trap 'rm -rf \"$tmp\"' EXIT",
        'fixes="$tmp/fixes"',
        ': > "$fixes"',
        "missing=0",
        "say() { # what to print, the install command on macOS, on Linux",
        '  [ "$missing" = 0 ] && echo "make setup needs programs that are missing or too old:"',
        '  echo "  - $1"',
        "  missing=1",
        '  if [ "$os" = macos ]; then fix=$2; else fix=$3; fi',
        '  [ -n "$fix" ] && printf "%s\\n" "$fix" >> "$fixes"',
        "  return 0",
        "}",
        "also() { # the command that checks a program another command needs (make lint), what to print, install",
        "  # offered with the rest, but setup goes on without it",
        "  $1 >/dev/null 2>&1 && return 0",
        '  echo "Also not installed: $2"',
        '  if [ "$os" = macos ]; then fix=$3; else fix=$4; fi',
        '  [ -n "$fix" ] && printf "%s\\n" "$fix" >> "$fixes"',
        "  return 0",
        "}",
        "need() { # program, what to print, install commands",
        '  command -v "$1" >/dev/null 2>&1 || say "$2" "$3" "$4"',
        "}",
        "# version check: program, the command that prints its version, floors (space-separated), what to print, install",
        "atleast() {",
        '  command -v "$1" >/dev/null 2>&1 || { say "$4" "$5" "$6"; return; }',
        '  found=$($2 2>&1 | grep -v "^Picked up " | grep -Eo "[0-9]+(\\.[0-9]+)*" | head -n 1)',
        '  [ -n "$found" ] || { say "$4 (no version printed by: $2)" "$5" "$6"; return; }',
        '  ok=$(echo "$found $3" | awk \'',
        '    function cmp(a, b,   x, y, i) { split(a, x, "."); split(b, y, ".");',
        "      for (i = 1; i <= 4; i++) { if (x[i] + 0 != y[i] + 0) return (x[i] + 0 > y[i] + 0) ? 1 : -1 } return 0 }",
        '    { split($1, f, "."); top = 0; ok = 0',
        '      for (i = 2; i <= NF; i++) { split($i, g, "."); if (g[1] + 0 > top) top = g[1] + 0;',
        "        if (f[1] + 0 == g[1] + 0 && cmp($1, $i) >= 0) ok = 1 }",
        "      if (f[1] + 0 > top) ok = 1; print ok }')",
        '  [ "$ok" = 1 ] || say "$4 (found $found)" "$5" "$6"',
        "}",
    ]
    for t in (t for t in tools if t["for"] == SETUP):
        what = f"{t['name']}: {t['install']}"  # the install text names the version the repo needs
        floor = t.get("floor") or []
        fixes = [install_line(t["id"], floor, os_name, mise, data) for os_name in OSES]
        # a floor that is another program's (uv's is Python's, which uv installs) is not this program's version
        if floor and not t.get("floor_is"):
            args = (t["check"][0], shlex.join(t["check"]), " ".join(floor), what, *fixes)
            lines.append("atleast " + " ".join(shlex.quote(a) for a in args))
        else:
            lines.append("need " + " ".join(shlex.quote(a) for a in (t["check"][0], what, *fixes)))
    for t in (t for t in tools if t["for"] != SETUP):
        fixes = [install_line(t["id"], t.get("floor") or [], os_name, mise, data) for os_name in OSES]
        if any(fixes):
            what = f"{t['name']}, for {t['for']}: {t['install']}"
            lines.append("also " + " ".join(shlex.quote(a) for a in (shlex.join(t["check"]), what, *fixes)))
    lines += [
        'if [ "${1:-}" != --after ] && [ -s "$fixes" ]; then',
        '  echo "make setup can install them with:"',
        '  sed "s/^/    /" "$fixes"',
        '  if [ "${YES:-}" = 1 ]; then answer=y; elif [ -t 0 ]; then printf "Install them now? [y/N] "; read -r answer; else answer=n; fi',
        '  case "$answer" in',
        "    y | Y | yes | Yes)",
        '      while IFS= read -r line; do sh -c "$line" </dev/null || printf "Failed: %s\\n" "$line"; done < "$fixes"',
        '      rm -rf "$tmp"  # exec skips the trap',
        '      exec sh "$0" --after',
        "      ;;",
        "  esac",
        "fi",
        'if [ "$missing" = 1 ]; then',
        '  echo "Install or update them (make setup YES=1 installs the ones it can), then run make setup again."',
        "  exit 1",
        "fi",
        'if [ "${1:-}" = --after ]; then',
        '  echo "Installed. Open a new terminal (or add ~/.local/bin and ~/.cargo/bin to PATH) so your shell finds them."',
        "fi",
    ]
    return "\n".join(lines) + "\n"
