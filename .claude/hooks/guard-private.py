#!/usr/bin/env python3
"""PreToolUse(Write|Edit|MultiEdit): block private terms, internal links and secrets before they are written.
Files under internal/ are exempt. Exit 2 = block, stderr goes back to Claude."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check  # noqa: E402  (reuses the same patterns as scripts/check.py)

event = json.load(sys.stdin)
ti = event.get("tool_input", {})
path = ti.get("file_path", "")
try:
    rel = str(Path(path).resolve().relative_to(ROOT))
except ValueError:
    sys.exit(0)  # outside this repo: not our business
if rel.startswith("internal/") or rel in check.SKIP_PRIVACY:
    sys.exit(0)

text = ti.get("content") or ti.get("new_string") or ""
text += "\n".join(e.get("new_string", "") for e in ti.get("edits", []) or [])
problems = []
for pat, what in check.GENERIC_PATTERNS:
    if re.search(pat, text):
        problems.append(what)
for m in check.EMAIL.finditer(text):
    if not check.EMAIL_OK.search(m.group(0)):
        problems.append(f"personal email {m.group(0)}")
terms = check.private_terms()
if terms:
    m = re.search(r"(?i)\b(" + "|".join(map(re.escape, terms)) + r")\b", text)
    if m:
        problems.append(f"private term '{m.group(0)}'")
if problems:
    print(
        f"Blocked write to {rel}: "
        + "; ".join(sorted(set(problems)))
        + ". Buildstrata is public: use generic wording, or put internal notes under internal/.",
        file=sys.stderr,
    )
    sys.exit(2)
