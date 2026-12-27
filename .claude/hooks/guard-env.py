#!/usr/bin/env python3
"""PreToolUse(Read|Grep|Glob|Edit|Write|MultiEdit|NotebookEdit|Bash): never open a real .env file, at any depth.

Blocks `.env` and every `.env.<name>` (`.env.local`, `.env.prod`, `.env.qa`...), in any letter case and through a
symlink, and allows only the committed templates: `.env.example`, `.env.sample`, `.env.template`, `.env.dist`.
A search glob that could match a real one, a search over a folder holding one, and a shell command that names one
are blocked too. This is the fail-closed half of the deny rules in .claude/settings.json, which name the real files
one by one so that the templates stay editable. Shell parsing can be evaded: this is a guard, not a sandbox.
Exit 2 = block, stderr goes back to Claude."""

import fnmatch
import json
import os
import re
import shlex
import sys
from pathlib import Path, PurePath

TEMPLATES = (".example", ".sample", ".template", ".dist")
ENV_FILE = re.compile(r"^\.env(\..+)?$")
SAMPLES = (".env", ".env.local", ".env.prod", ".env.production", ".env.development.local")  # what a glob may reach
SKIP_DIRS = {".git", "node_modules", ".venv", "vendor", "target", "build", "dist", ".mypy_cache", ".ruff_cache"}


def real_env(name: str) -> bool:
    name = name.casefold()
    return bool(ENV_FILE.match(name)) and not name.endswith(TEMPLATES)


def blocked_path(path: str) -> bool:
    """The path, or the file a symlink points at, is a real env file."""
    names = {PurePath(path).name}
    try:
        names.add(PurePath(os.path.realpath(path)).name)
    except (OSError, ValueError):
        pass
    return any(real_env(n) for n in names)


def expand_braces(pattern: str) -> list[str]:
    parts = [pattern]
    while any("{" in p and "}" in p for p in parts):  # expand braces, one level at a time
        out = []
        for p in parts:
            m = re.search(r"\{([^{}]*)\}", p)
            out += [p[: m.start()] + alt + p[m.end() :] for alt in m.group(1).split(",")] if m else [p]
        if out == parts:
            break
        parts = out
    return parts


def blocked_glob(pattern: str, names: tuple[str, ...] = ()) -> bool:
    """A search glob that could match a real env file (`.env*`, `**/.env*`, `{.env,x}`, `.env.staging`...),
    or one of `names` (the real env files actually present). A negated glob (`!*.md`) fails closed."""
    for g in re.split(r"[\s,]+(?![^{]*\})", pattern.strip()):
        if g.startswith("!"):
            return True
        for p in expand_braces(g):
            last = (p.replace("\\", "/").rsplit("/", 1)[-1] or p).casefold()
            if real_env(last) or any(fnmatch.fnmatch(n.casefold(), last) for n in SAMPLES + names):
                return True
    return False


def tree_envs(folder: str) -> list[str]:
    """Every real env file a recursive search of `folder` could read."""
    root = Path(folder)
    if not root.is_dir():
        return []
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        found += [os.path.join(dirpath, f) for f in filenames if real_env(f)]
    return found


def command_names_env(command: str) -> bool:
    try:
        words = shlex.split(command, comments=False, posix=True)
    except ValueError:  # unparsable: fall back to a plain scan, failing closed
        words = re.split(r"[\s;&|<>()'\"`=]+", command)
    for w in words:
        for piece in re.split(r"[;&|<>()`=,]+", w):
            if piece and (blocked_path(piece) or ("*" in piece or "?" in piece or "{" in piece) and blocked_glob(piece)):
                return True
    return False


def deny(why: str) -> None:
    print(
        f"Blocked: {why}. A real .env file may hold secrets, so it is never opened here. Use its committed "
        "template (.env.example) for the variable names, or ask the person for a value.",
        file=sys.stderr,
    )
    sys.exit(2)


event = json.load(sys.stdin)
tool = event.get("tool_name", "")
ti = event.get("tool_input", {}) or {}

for key in ("file_path", "notebook_path"):
    if ti.get(key) and blocked_path(ti[key]):
        deny(f"{PurePath(ti[key]).name}")
if ti.get("glob") and blocked_glob(ti["glob"]):
    deny(f"the search glob {ti['glob']!r} can match a real .env file")
if tool == "Glob" and ti.get("pattern") and blocked_glob(ti["pattern"]):
    deny(f"the pattern {ti['pattern']!r} can match a real .env file")
if tool == "Grep":
    where = ti.get("path") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    if blocked_path(where):
        deny(PurePath(where).name)
    found = tree_envs(where)
    if found and (not ti.get("glob") or blocked_glob(ti["glob"], tuple(os.path.basename(f) for f in found))):
        deny(f"searching {where} would read {found[0]}; narrow the search with a glob such as '*.py', or search a subfolder")
if tool == "Bash" and command_names_env(ti.get("command", "")):
    deny("the command names a real .env file")
sys.exit(0)
