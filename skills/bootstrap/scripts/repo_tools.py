"""The programs a generated repo needs, from data/repo-tools.yaml (#48, #56).

generate.py writes two files into each repo from one list, so the two checks cannot drift apart:
- `.buildstrata/tools.json`: every tool, with what it is for, the version the repo needs and how to install it.
  `buildstrata:doctor --profile` reads it and compares versions.
- `scripts/check-tools.sh`: `make setup` runs it first. It checks that each tool setup needs is on PATH and, when
  one is missing, prints each missing one with the version and how to install it, then stops setup.
"""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import yaml
from conditions import evaluate

DATA = Path(__file__).resolve().parents[3] / "data" / "repo-tools.yaml"
SETUP = "setup"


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


def check_script(tools: list[dict]) -> str:
    """A POSIX sh script that stops `make setup` when a tool setup needs is not on PATH, naming each one."""
    lines = [
        "#!/bin/sh",
        "# Written by Buildstrata from .buildstrata/tools.json: `make setup` runs it first.",
        "# It checks that each program setup needs is installed, and names every missing one with how to get it.",
        "missing=0",
        "need() { # program, what to print",
        '  if ! command -v "$1" >/dev/null 2>&1; then',
        '    [ "$missing" = 0 ] && echo "make setup needs programs that are not installed:"',
        '    echo "  - $2"',
        "    missing=1",
        "  fi",
        "}",
    ]
    for t in (t for t in tools if t["for"] == SETUP):
        what = f"{t['name']}: {t['install']}"  # the install text names the version the repo needs
        lines.append(f"need {shlex.quote(t['check'][0])} {shlex.quote(what)}")
    lines += [
        'if [ "$missing" = 1 ]; then',
        '  echo "Install them, then run make setup again."',
        "  exit 1",
        "fi",
    ]
    return "\n".join(lines) + "\n"
