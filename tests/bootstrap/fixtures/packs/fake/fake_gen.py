"""Offline stand-in for a project generator: `fake_gen.py <pin> <name>` writes <cwd>/<name>.

A file `mode` beside this script changes what it does: `fail` exits 1 after writing, `nothing` writes no folder, `hang`
starts a sleeping child, writes its pid to `pid` beside this script, and sleeps; `linger` does the
same but exits 0 and leaves the child behind.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILES = (
    "README.md",
    "AGENTS.md",
    "node_modules/x",
    "src/app.py",
    "app/__pycache__/x.pyc",
    ".git/hooks/pre-commit",
    ".buildstrata/stack.json",
    "CLAUDE.md",
    ".mcp.json",
    ".github/workflows/ci.yml",
    ".claude/settings.json",
    "docs/.claude/settings.json",
    "docs/CLAUDE.md",
)

mode = (HERE / "mode").read_text().strip() if (HERE / "mode").is_file() else ""
name = sys.argv[-1]
if mode != "nothing":
    out = Path(name)
    for rel in FILES:
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"generated {rel}\n")
    (out / "gradlew").write_text("#!/bin/sh\n")
    os.symlink("/etc/hosts", out / "link")
    os.symlink("src", out / "linked_dir")
if mode in ("hang", "linger"):
    quiet = subprocess.DEVNULL  # a child that holds our stderr would make the test wait for it
    child = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)"], stdout=quiet, stderr=quiet)
    (HERE / "pid.part").write_text(str(child.pid))
    os.replace(HERE / "pid.part", HERE / "pid")
if mode == "hang":
    time.sleep(60)
print("fake generator ran for", name)
sys.exit(1 if mode == "fail" else 0)
