"""Offline stand-in for a project generator: `fake_gen.py <pin> <name>` writes <cwd>/<name>.

A file `mode` beside this script changes what it does: `fail` exits 1 after writing, `nothing` writes no folder.
"""

import os
import sys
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
print("fake generator ran for", name)
sys.exit(1 if mode == "fail" else 0)
