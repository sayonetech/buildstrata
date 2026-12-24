#!/usr/bin/env python3
"""Secret scan, one file for three users.

Hook mode (no arguments): PreToolUse(Write|Edit|MultiEdit|NotebookEdit) blocks a write that holds a well-known secret,
or that targets a .env file. Reads the hook JSON on stdin. Exit 2 blocks the tool call and sends stderr back to
Claude (Claude Code hooks docs); anything else, including input it cannot read, lets the call go on. Standard library only. The patterns are
deliberately narrow, so plain text is never blocked. The secret itself is never printed.

File mode (`block-secrets.py [--] FILE...`): scans the files named, for Lefthook (staged files) and CI (tracked files).
Prints each finding as `path: what` on stderr and exits 1; folders, links, missing and unreadable files are skipped.
Text is read as UTF-8, as UTF-16 or UTF-32 when a byte order mark says so, and again with the NUL bytes removed, so
BOM-less UTF-16 and UTF-32 are scanned too. Lefthook passes the staged file names, and this scans the
working-tree copy of each, not the staged blob, so a partly staged file can differ from what is committed.

Limits: in hook mode it sees only file-tool writes, not what a Bash command writes, and it fails open:
if python3 is missing the hook cannot run, and Claude Code then does not block the call.
"""

import json
import re
import sys
from pathlib import Path, PurePosixPath

PATTERNS = [
    ("aws access key id", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("private key header", r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY(?: BLOCK)?-----"),
    ("github token", r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    ("github fine-grained token", r"\bgithub_pat_[A-Za-z0-9_]{22,}"),
    ("slack token", r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    ("stripe live key", r"\b[sr]k_live_[A-Za-z0-9]{20,}"),
    ("anthropic key", r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    ("google api key", r"\bAIza[0-9A-Za-z_-]{35}\b"),
]
ENV_FILE = re.compile(r"^\.env(?:\..+)?$")
ENV_TEMPLATE = (".example", ".sample", ".template")  # compared on the lower-cased name, like ENV_FILE


def written_text(tool_input: dict) -> str:
    """Everything the call would write: Write `content`, Edit `new_string` (hooks docs) and NotebookEdit `new_source`
    (the tool's input schema). `edits[].new_string` is scanned too as a precaution; its shape is not documented."""
    parts = [tool_input.get("content"), tool_input.get("new_string"), tool_input.get("new_source")]
    parts += [e.get("new_string") for e in tool_input.get("edits") or [] if isinstance(e, dict)]
    return "\n".join(p for p in parts if isinstance(p, str))


def problems(tool_input: dict) -> list[str]:
    found = [what for what, pattern in PATTERNS if re.search(pattern, written_text(tool_input))]
    path = tool_input.get("file_path")
    name = PurePosixPath(str(path).replace("\\", "/")).name.casefold() if isinstance(path, str) else ""
    if ENV_FILE.match(name) and not name.endswith(ENV_TEMPLATE):
        found.append(f"protected file {name}")
    return found


BOMS = [  # longest first: the UTF-32 LE mark starts like the UTF-16 LE one
    (b"\xff\xfe\x00\x00", "utf-32"),
    (b"\x00\x00\xfe\xff", "utf-32"),
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xff\xfe", "utf-16"),
    (b"\xfe\xff", "utf-16"),
]


def texts(data: bytes) -> list[str]:
    """The ways a file's bytes can be read as text: UTF-8, the codec a BOM names, and UTF-8 with NUL bytes removed."""
    out = [data.decode("utf-8", errors="replace"), data.replace(b"\x00", b"").decode("utf-8", errors="replace")]
    for bom, codec in BOMS:
        if data.startswith(bom):
            out.append(data.decode(codec, errors="replace"))
            break
    return out


def scan_files(paths: list[str]) -> int:
    bad = 0
    for path in paths:
        p = Path(path)
        try:
            if p.is_symlink() or not p.is_file():
                continue
            data = p.read_bytes()
        except OSError:
            continue
        for what in problems({"file_path": path, "content": "\n".join(texts(data))}):
            print(f"{path}: {what}", file=sys.stderr)
            bad = 1
    return bad


def main() -> int:
    args = sys.argv[1:]
    if args:
        return scan_files(args[1:] if args[0] == "--" else args)
    try:
        tool_input = json.load(sys.stdin).get("tool_input")
    except (ValueError, AttributeError):
        return 0
    if not isinstance(tool_input, dict):
        return 0
    found = problems(tool_input)
    if found:
        print(
            "Blocked: " + "; ".join(found) + ". Keep secrets out of files Claude writes: read them from the environment "
            "or a secrets manager, and use a .env.example with placeholders.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
