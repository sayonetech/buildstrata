#!/usr/bin/env python3
"""Create a generated infra repo's Terraform lock files on the bootstrap's first run, so they are in its first commit
(#134). Run it before that commit, for every repo:

    python3 -I tf_lock.py <repo path>

It prints one JSON line:
    {}                     the repo holds no Terraform starter, or this is the demo: nothing to do
    {"locked": [paths]}    both lock files are there (made now, or already), paths from the repo root
    {"left": "<why>"}      not made: the README's "First day" step 2 is still to do; say why in the finish message

It runs the repo's own `make lock` (`make tf-lock` where the infra is a folder of a monorepo), which records the
provider checksums for Linux CI and both kinds of Mac. That needs Terraform (or OpenTofu, the Makefile's `TF`) and the
network. A failed run leaves no half-written lock file behind. Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

LOCK = ".terraform.lock.hcl"
# Seconds. Two roots, each init then a lock for three platforms, took 531 s on 2026-12-30; generation.md says "about
# ten minutes". 1500 s leaves room for a slow network (about three times the measured run). The variable is for tests.
DEFAULT_TIMEOUT = 1500


def timeout(env=os.environ) -> int:
    """BUILDSTRATA_TF_LOCK_TIMEOUT as a positive number of seconds, else the default (a bad value never raises)."""
    raw = env.get("BUILDSTRATA_TF_LOCK_TIMEOUT")
    if raw is None:
        return DEFAULT_TIMEOUT
    try:
        value = int(raw)
    except ValueError:
        value = 0
    if value > 0:
        return value
    print(f"tf_lock.py: BUILDSTRATA_TF_LOCK_TIMEOUT={raw!r} is not a positive number; using {DEFAULT_TIMEOUT} s", file=sys.stderr)
    return DEFAULT_TIMEOUT


TIMEOUT = timeout()
DEMO = "# Buildstrata demo"  # the first line of the demo workspace's project-profile.yaml (SKILL.md, Demo)


def demo(repo: Path) -> bool:
    for d in (repo, repo.parent):
        profile = d / "project-profile.yaml"
        if profile.is_file() and profile.read_text(encoding="utf-8").startswith(DEMO):
            return True
    return False


def reason(output: str) -> str:
    """The line that says what went wrong: Terraform's `Error: ...` (its box and colours stripped), else the last line."""
    lines = [re.sub(r"\x1b\[[0-9;]*m", "", line).strip(" \t│╷╵") for line in output.splitlines()]
    lines = [line for line in lines if line]
    errors = [line for line in lines if line.startswith("Error:")]
    return (errors or lines or [""])[0 if errors else -1]


def terraform_dir(repo: Path) -> Path | None:
    for d in (repo, repo / "infra"):
        if (d / "versions.tf").is_file() and (d / "bootstrap").is_dir():
            return d
    return None


def binary(repo: Path) -> str:
    makefile = repo / "Makefile"
    text = makefile.read_text(encoding="utf-8") if makefile.is_file() else ""
    m = re.search(r"^TF \?= (\S+)$", text, re.MULTILINE)
    return m.group(1) if m else "terraform"


def lock(repo: Path) -> dict:
    tf = terraform_dir(repo)
    if tf is None or demo(repo):
        return {}
    files = [tf / LOCK, tf / "bootstrap" / LOCK]
    rel = [f.relative_to(repo).as_posix() for f in files]
    if all(f.is_file() for f in files):
        return {"locked": rel}
    tool = binary(repo)
    if not shutil.which(tool):
        name = "OpenTofu" if tool == "tofu" else "Terraform"
        return {"left": f"{name} is not installed (`{tool}` is not on PATH)"}
    target = "lock" if tf == repo else "tf-lock"
    before = {f for f in files if f.is_file()}
    try:
        # A session of its own, so a timeout stops make's children (terraform) too: none writes a lock file afterwards.
        p = subprocess.Popen(
            ["make", "-C", str(repo), target],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
            start_new_session=True,
        )
        try:
            out, err = p.communicate(timeout=TIMEOUT)
            why = None if p.returncode == 0 else reason(err + "\n" + out) or f"`make {target}` failed"
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.communicate()
            why = f"`make {target}` took longer than {TIMEOUT} s (a slow or missing network?)"
    except OSError as e:
        why = f"`make {target}` could not run: {e}"
    if why is None and not all(f.is_file() for f in files):
        why = f"`make {target}` made no {LOCK}"
    if why:
        for f in files:
            if f not in before:
                f.unlink(missing_ok=True)
        return {"left": why}
    return {"locked": rel}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: tf_lock.py <repo path>", file=sys.stderr)
        return 2
    print(json.dumps(lock(Path(args[0]).resolve())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
