#!/usr/bin/env python3
"""Start a bootstrap demo on the invented sample project (issue #14). Copies files; runs and installs nothing.

    demo.py create [--into DIR] [--example clinic] [--root PLUGIN_ROOT]

Copies `examples/<example>/` of the plugin (the PRD, the estimate sheet and its `estimate.yaml`, and a draft
`project-profile.yaml` with prepared answers) into a new folder `buildstrata-demo` inside DIR (default: the current
folder). When that folder exists, the next free one is used (`buildstrata-demo-2`, `-3`, ...), so a second demo never
touches the first. Nothing outside the new folder is written; symlinks in the example are refused.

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
ASKS = re.compile(r"^# .*the demo asks ([A-Z0-9, and]+) itself", re.M)


def free_folder(into: Path) -> Path:
    for n in range(1, 1000):
        candidate = into / (FOLDER if n == 1 else f"{FOLDER}-{n}")
        if not candidate.exists() and not candidate.is_symlink():
            return candidate
    raise ValueError("too many demo folders here; remove some first")


def create(into: Path, example: str, root: Path) -> dict:
    src = root / "examples" / example
    if not re.fullmatch(r"[a-z0-9-]+", example) or not (src / "project-profile.yaml").is_file():
        raise ValueError(f"no example named {example!r} in {root / 'examples'}")
    for p in src.rglob("*"):
        if p.is_symlink():
            raise ValueError(f"{p}: the example must not hold symlinks")
    into = into.resolve()
    if not into.is_dir():
        raise ValueError(f"{into}: not a folder")
    dest = free_folder(into)
    # README.md describes the example for this repo; a workspace may hold only what SKILL.md Step 1.4 allows
    try:
        shutil.copytree(src, dest, symlinks=False, ignore=shutil.ignore_patterns("README.md"))  # never merges into dest
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)  # a half-copied folder would push the next demo to -2
        raise
    head = (dest / "project-profile.yaml").read_text(encoding="utf-8")
    found = ASKS.search(head)
    asks = re.findall(r"[A-Z]+\d+", found.group(1)) if found else []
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
