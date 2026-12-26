#!/usr/bin/env python3
"""Start a bootstrap demo on the invented sample project (issue #14). Copies files; runs and installs nothing.

    demo.py create [--into DIR] [--example clinic] [--root PLUGIN_ROOT]

Copies `examples/<example>/` of the plugin (the PRD, the estimate sheet and its `estimate.yaml`, and a draft
`project-profile.yaml` with prepared answers) into a new folder `buildstrata-demo` inside DIR (default: the current
folder). When that folder exists, the next free one is used (`buildstrata-demo-2`, `-3`, ...), so a second demo never
touches the first; two runs at once each claim their own folder. Nothing outside the new folder is written; symlinks
in the example are refused, and --root must be a Buildstrata plugin (it holds .claude-plugin/plugin.json).

Prints `{"folder": <absolute path>, "example": <name>, "asks": [question ids the demo leaves for the person]}`.
Exit 0 done; 2 bad arguments or the example is missing.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[3]
FOLDER = "buildstrata-demo"
# The profile's header names the questions the demo leaves open: "# ... the demo asks A3, B2 and C2 itself."
ASKS = re.compile(r"^# .*\bthe demo asks (.+?) itself", re.M)
QUESTION_ID = re.compile(r"\b[A-Z]+\d+\b")


def claim_folder(into: Path) -> Path:
    """Create and return the first free demo folder. mkdir is atomic, so a run never takes another run's folder."""
    for n in range(1, 1000):
        candidate = into / (FOLDER if n == 1 else f"{FOLDER}-{n}")
        try:
            candidate.mkdir()  # fails on anything already there, a symlink included
        except FileExistsError:
            continue
        return candidate
    raise ValueError("too many demo folders here; remove some first")


def demo_asks(profile: Path) -> list:
    found = ASKS.search(profile.read_text(encoding="utf-8"))
    asks = QUESTION_ID.findall(found.group(1)) if found else []
    if not asks:  # a reworded header would otherwise leave the demo with nothing to ask
        raise ValueError(f"{profile}: its header must say which questions 'the demo asks ... itself'")
    return asks


def create(into: Path, example: str, root: Path) -> dict:
    if not (root / ".claude-plugin" / "plugin.json").is_file():
        raise ValueError(f"{root}: not a Buildstrata plugin folder")
    examples = root / "examples"
    src = examples / example
    if not re.fullmatch(r"[a-z0-9-]+", example) or not (src / "project-profile.yaml").is_file():
        raise ValueError(f"no example named {example!r} in {examples}")
    if examples.is_symlink() or src.is_symlink():
        raise ValueError(f"{src}: the example must not be a symlink")
    for p in src.rglob("*"):
        if p.is_symlink():
            raise ValueError(f"{p}: the example must not hold symlinks")
    asks = demo_asks(src / "project-profile.yaml")
    into = into.resolve()
    if not into.is_dir():
        raise ValueError(f"{into}: not a folder")
    dest = claim_folder(into)
    # README.md describes the example for this repo; a workspace may hold only what SKILL.md Step 1.4 allows
    try:
        # dest is the empty folder this run just made, so nothing of another run's is merged into
        shutil.copytree(src, dest, symlinks=False, ignore=shutil.ignore_patterns("README.md"), dirs_exist_ok=True)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)  # a half-copied folder would push the next demo to -2
        raise
    return {"folder": str(dest), "example": example, "asks": asks}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Start a Buildstrata bootstrap demo on an invented sample project")
    sub = ap.add_subparsers(dest="action", required=True)
    c = sub.add_parser("create")
    c.add_argument("--into", default=".", help="the folder to create the demo folder in (default: here)")
    c.add_argument("--example", default="clinic", help="which example under examples/ (default: clinic)")
    c.add_argument("--root", default=str(DEFAULT_ROOT), help="plugin root")
    args = ap.parse_args(argv)
    try:
        print(json.dumps(create(Path(args.into), args.example, Path(args.root))))
    except (ValueError, OSError) as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
