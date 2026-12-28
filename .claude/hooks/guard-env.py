#!/usr/bin/env python3
"""PreToolUse(Read|Grep|Glob|Edit|Write|MultiEdit|NotebookEdit|Bash): never open a real .env file, at any depth.

Blocks `.env` and every `.env.<name>` (`.env.local`, `.env.prod`, `.env.qa`...), in any letter case and through a
symlink, and allows only the committed templates: `.env.example`, `.env.sample`, `.env.template`, `.env.dist`.
A search glob that could match a real one, a search over a folder holding one, and a shell command that names one
are blocked too. It backs the deny rules in .claude/settings.json (`.env` and `.env.*` at any depth, the templates
carved out with `!` rules), which cover Read only; the hook covers searches, edits and shell commands. Its settings
entry turns every non-zero exit into 2 (python3 missing, too old or crashing),
and sets `onFailure: block`.
Shell parsing can be evaded: this is a guard, not a sandbox.
Exit 2 = block, stderr goes back to Claude."""

from __future__ import annotations  # parses on python3 older than 3.10 too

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
SKIP_DIRS = {".git"}  # only what a search never reads; node_modules, build and the rest can be searched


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


def expand_braces(pattern: str) -> list[str] | None:
    """Every brace alternative of `pattern`; None past 512 of them, which callers treat as blocked."""
    parts = [pattern]
    while any("{" in p and "}" in p for p in parts):  # expand braces, one level at a time
        out = []
        for p in parts:
            m = re.search(r"\{([^{}]*)\}", p)
            out += [p[: m.start()] + alt + p[m.end() :] for alt in m.group(1).split(",")] if m else [p]
        if len(out) > 512:
            return None
        if out == parts:
            break
        parts = out
    return parts


def split_globs(pattern: str) -> list[str] | None:
    """Split a glob list on commas and spaces outside braces; None for nested or unbalanced braces."""
    out, cur, depth = [], "", 0
    for ch in pattern.strip():
        if ch == "{":
            depth += 1
            if depth > 1:
                return None
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return None
        elif depth == 0 and (ch == "," or ch.isspace()):
            if cur:
                out.append(cur)
            cur = ""
            continue
        cur += ch
    if depth:
        return None
    return out + ([cur] if cur else [])


def blocked_glob(pattern: str, names: tuple[str, ...] = ()) -> bool:
    """A search glob that could match a real env file (`.env*`, `**/.env*`, `{.env,x}`, `.env.staging`...),
    or one of `names` (the real env files actually present). A negated glob (`!*.md`), an escape, a class, or
    nested or unbalanced braces fail closed: fnmatch and ripgrep read those differently."""
    globs = split_globs(pattern)
    if globs is None:
        return True
    for g in globs:
        if g.startswith("!") or "\\" in g or "[" in g:
            return True
        expanded = expand_braces(g)
        if expanded is None:
            return True
        for p in expanded:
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


def word_names_env(word: str) -> bool:
    """A shell word, braces expanded, names a real env file or a shell glob (`*`, `?`, `[...]`) that matches one."""
    expanded = expand_braces(word)
    if expanded is None:
        return True
    for w in expanded:
        raw = w.replace("\\", "")
        # the literal text first, so a class match can never hide a name; then with each [...] class read as `?`
        for piece in re.split(SHELL_SPLIT, raw):
            if piece and blocked_path(piece):
                return True
        # the narrow class pattern stops at a space, `;`, a quote or a bracket; an escaped one inside a class
        # (`.en[v\ ]`) needs the wide pattern too, which is safe now that the literal text was checked above
        for piece in [*re.split(SHELL_SPLIT, SHELL_CLASS.sub("?", raw)), *re.split(SHELL_SPLIT, WIDE_SHELL_CLASS.sub("?", raw))]:
            last = (piece.rsplit("/", 1)[-1] or piece).casefold()
            if piece and blocked_path(piece):
                return True
            if last.startswith(".") and "[" in last:  # a class the pattern above could not read: fail closed
                return True
            if any(c in last for c in "*?"):
                if last.startswith("."):
                    if glob_reaches_env(last):
                        return True
                # find -name, grep --include and git pathspecs let * and ? match a leading dot; the shell's own
                # globs do not. So a glob without one is checked against the samples, and fully only when it
                # spells `env`: `*env.staging`, `????`. A bare `*`, `*.md` and, knowingly, `*.staging` still pass.
                elif last != "*" and (any(fnmatch.fnmatchcase(s, last) for s in SAMPLES) or ("env" in last and glob_reaches_env(last))):
                    return True
    return False


SHELL_SPLIT = r"[\s;&|<>()'\"`=,:$]+"
# a shell bracket class: `[!...]` or `[^...]`, a leading `]` as a member, POSIX `[:alpha:]`, `[.x.]` and `[=x=]`;
# never across a space, `/`, a quote, `;` or a bracket, which no single file-name class holds
SHELL_CLASS = re.compile(r"\[[!^]?\]?(?:\[:[a-z]+:\]|\[\.[^\s/\]]*?\.\]|\[=[^\s/\]]*?=\]|[^\]\s/;'\"()])*\]")
WIDE_SHELL_CLASS = re.compile(r"\[[!^]?\]?(?:\[:[a-z]+:\]|[^\]/])*\]")


def _glob_step(glob: str, states: set[int], ch: str | None) -> set[int]:
    """Advance the glob's positions over one character (`*` and `?` only); None just follows the stars."""
    if ch is not None:
        states = {i if glob[i] == "*" else i + 1 for i in states if i < len(glob) and glob[i] in ("*", "?", ch)}
    out, todo = set(states), list(states)
    while todo:  # a `*` may also match nothing
        i = todo.pop()
        if i < len(glob) and glob[i] == "*" and i + 1 not in out:
            out.add(i + 1)
            todo.append(i + 1)
    return out


def glob_reaches_env(glob: str) -> bool:
    """`glob` (lower case; `*` and `?` only, classes already read as `?`) can match `.env`, or `.env.` followed by
    anything, unless it ends in a literal template suffix (`.en?.example`)."""
    if glob.endswith(TEMPLATES):
        return False
    states = _glob_step(glob, {0}, None)
    for ch in ".env":
        states = _glob_step(glob, states, ch)
    if len(glob) in states:  # matches `.env` itself
        return True
    states = _glob_step(glob, states, ".")
    return any(i < len(glob) for i in states)  # something is left to spell a suffix


def command_names_env(command: str) -> bool:
    """A tripwire, not a wall: a command that builds the name at run time (`cat "$X"`, `printf`-built names) still passes.
    Checks each shell word and the raw text, so quoted `bash -c`, `python -c` and `git show HEAD:<file>` are seen."""
    try:
        words = shlex.split(command, comments=False, posix=True)
    except ValueError:  # unparsable: the raw text below is still scanned
        words = []
    return any(word_names_env(w) for w in [*words, command])


def deny(why: str) -> None:
    print(
        f"Blocked: {why}. A real .env file may hold secrets, so it is never opened here. Use its committed "
        "template (.env.example) for the variable names, or ask the person for a value.",
        file=sys.stderr,
    )
    sys.exit(2)


def main() -> None:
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


try:
    main()
except SystemExit:
    raise
except Exception as error:  # any other failure blocks: an exit that is not 2 would let the call through
    print(f"Blocked: the .env guard failed ({type(error).__name__}: {error}), so nothing it covers is allowed.", file=sys.stderr)
    sys.exit(2)
sys.exit(0)
