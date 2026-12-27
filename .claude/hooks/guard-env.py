#!/usr/bin/env python3
"""PreToolUse(Read|Grep|Edit|Write|MultiEdit|NotebookEdit): never open a real .env file, at any depth.

Blocks `.env` and every `.env.<name>` (`.env.local`, `.env.prod`, `.env.qa`...), and allows only the committed
templates: `.env.example`, `.env.sample`, `.env.template`, `.env.dist`. This is the fail-closed half of the deny
rules in .claude/settings.json, which name the real files one by one so that the templates stay editable.
Exit 2 = block, stderr goes back to Claude."""

import json
import re
import sys
from pathlib import PurePath

TEMPLATES = (".example", ".sample", ".template", ".dist")
ENV_FILE = re.compile(r"^\.env(\..+)?$")


def blocked(path: str) -> bool:
    name = PurePath(path).name
    return bool(ENV_FILE.match(name)) and not name.endswith(TEMPLATES)


event = json.load(sys.stdin)
ti = event.get("tool_input", {}) or {}
paths = [ti.get(k) for k in ("file_path", "notebook_path", "path")]
paths += [ti.get("glob") or ""]
for p in filter(None, paths):
    if blocked(p):
        print(
            f"Blocked: {PurePath(p).name} may hold real secrets, so it is never opened here. "
            "Use its committed template (.env.example) for the variable names, or ask the person for a value.",
            file=sys.stderr,
        )
        sys.exit(2)
sys.exit(0)
