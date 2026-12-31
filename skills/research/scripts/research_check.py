#!/usr/bin/env python3
"""Check a feature research note (buildstrata:research).

Usage: research_check.py <note.md> [--spec <spec.md>]

A note has a `# <question>` title, a `Date: YYYY-MM-DD` line, a `Needs:` line (on the Date line or its own), and
three sections: `## Findings` (bullets or numbered items, each with a web link and `seen YYYY-MM-DD`, no seen date
after the note's date; `###` subheadings are fine; every other line there fails), `## Not verified` (not empty;
"None." is fine) and `## What this means for the spec` (not empty). When nothing could be sourced, Findings holds
only `None sourced.` and Not verified lists the points: the note passes with "none_sourced": true.
A repeated section is read as one. Links: `[text](url)`, `[text](url "title")`, `<url>`, a bare URL, or
`[text][ref]` with a `[ref]: url` line in the note; the host must be a real domain.
With --spec, the feature spec must name the note (its path or its file name).

Prints one line of JSON and exits 0 when the note is sound, 1 when it has problems, 2 on bad usage or an
unreadable file (message on stderr):

  {"ok": false, "findings": 2, "unlinked": ["..."], "undated": ["..."], "spec_links_note": true,
   "none_sourced": false, "problems": ["..."]}

Standard library only.
"""

import datetime
import json
import re
import sys
from pathlib import Path

DATE = re.compile(r"^\s*Date:\s*(\d{4}-\d{2}-\d{2})\b", re.M)
NEEDS = re.compile(r"(^|[ \t])Needs:[ \t]*\S", re.M)
URL = re.compile(r"https?://[^\s<>()\[\]\"']+")
HOST = re.compile(r"^https?://[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?::\d+)?(?:[/?#]|$)")
REF_USE = re.compile(r"\[[^\]]+\]\[([^\]]+)\]")
REF_DEF = re.compile(r"^\s{0,3}\[([^\]]+)\]:\s*(\S+)", re.M)
SEEN = re.compile(r"\bseen:?\s+(?:on\s+)?\**([^\s*]+?)\**[).,;:]*(?=\s|$)", re.I)
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
NONE_SOURCED = re.compile(r"^none sourced\.?$", re.I)
SECTIONS = ("Findings", "Not verified", "What this means for the spec")


def _date(text):
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def _sections(text):
    """Map each `## ` heading to its body lines, skipping fenced code."""
    out, current, fenced = {}, None, False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            if current is not None:
                out[current].append(None)
            continue
        if not fenced and line.startswith("## "):
            current = line[3:].strip()
            out.setdefault(current, [])  # a repeated section is read as one
        elif current is not None:
            out[current].append(None if fenced else line)
    return out


def _items(lines):
    """(items, stray lines, none_sourced). Every bullet or numbered item, nested ones too, is its own finding, with
    its indented continuation lines. `###` headings and reference definitions are skipped; any other line is stray.
    None marks fenced lines, which are skipped (an example, not a finding)."""
    items, stray, cur, none_sourced = [], [], None, False
    for line in lines:
        if line is not None and cur is not None and line.startswith((" ", "\t")) and not ITEM.match(line):
            cur += " " + line.strip()
            continue
        if cur is not None:
            items.append(cur)
            cur = None
        if line is None:
            pass
        elif not line.strip() or line.lstrip().startswith("#") or REF_DEF.match(line):
            pass
        elif ITEM.match(line):
            cur = ITEM.sub("", line, count=1).strip()
        elif NONE_SOURCED.match(line.strip()):
            none_sourced = True
        else:
            stray.append(line.strip())
    if cur is not None:
        items.append(cur)
    return items, list(dict.fromkeys(stray)), none_sourced


def _linked(item, refs):
    urls = [u.rstrip(".,;:") for u in URL.findall(item)] + [refs[r.lower()] for r in REF_USE.findall(item) if r.lower() in refs]
    return any(HOST.match(u) for u in urls)


def check(note_text, spec_text=None, note_path=None):
    problems = []
    if not re.search(r"^# \S", note_text, re.M):
        problems.append("no `# <question>` title")
    m = DATE.search(note_text)
    note_date = _date(m.group(1)) if m else None
    if note_date is None:
        problems.append("no valid `Date: YYYY-MM-DD` line")
    if not NEEDS.search(note_text):
        problems.append("no `Needs:` line (what the feature needs from this research)")

    sections = _sections(note_text)
    for name in SECTIONS:
        if name not in sections:
            problems.append(f"no `## {name}` section")
        elif name != "Findings" and not any(line and line.strip() for line in sections[name]):
            problems.append(f'`## {name}` is empty (write "None." if nothing is left)')

    findings, stray, none_sourced = _items(sections.get("Findings", []))
    refs = {k.lower(): v for k, v in REF_DEF.findall(note_text)}
    unlinked, undated = [], []
    for f in findings:
        if not _linked(f, refs):
            unlinked.append(f)
        seen = SEEN.findall(f)
        if not seen:
            undated.append(f)
            continue
        for value in seen:
            d = _date(value)
            if d is None:
                problems.append(f"finding has an invalid seen date: {f}")
            elif note_date and d > note_date:
                problems.append(f"finding seen after the note's date: {f}")
    problems += [f"a line in `## Findings` is not a finding with a source (make it a bullet, or move it): {x}" for x in stray]
    none_sourced = none_sourced and not findings
    if none_sourced:
        not_verified = [x.strip() for x in sections.get("Not verified", []) if x and x.strip()]
        if not not_verified or all(re.fullmatch(r"none\.?", x, re.I) for x in not_verified):
            problems.append("`None sourced.` needs the points that could not be sourced under `## Not verified`")
    elif "Findings" in sections and not findings:
        problems.append('`## Findings` has no findings (write "None sourced." if nothing could be sourced)')
    problems += [f"finding has no web link: {f}" for f in unlinked]
    problems += [f"finding has no `seen YYYY-MM-DD`: {f}" for f in undated]

    links = None
    if spec_text is not None:
        name = Path(note_path).name if note_path else None
        links = bool(name) and (str(note_path) in spec_text or name in spec_text)
        if not links:
            problems.append("the spec does not link this note")

    return {
        "ok": not problems,
        "findings": len(findings),
        "unlinked": unlinked,
        "undated": undated,
        "spec_links_note": links,
        "none_sourced": none_sourced,
        "problems": problems,
    }


def main(argv):
    args = argv[1:]
    spec = None
    if "--spec" in args:
        i = args.index("--spec")
        if i + 1 >= len(args):
            print("usage: research_check.py <note.md> [--spec <spec.md>]", file=sys.stderr)
            return 2
        spec = args[i + 1]
        del args[i : i + 2]
    if len(args) != 1:
        print("usage: research_check.py <note.md> [--spec <spec.md>]", file=sys.stderr)
        return 2
    try:
        note_text = Path(args[0]).read_text(encoding="utf-8-sig")
        spec_text = Path(spec).read_text(encoding="utf-8-sig") if spec else None
    except (OSError, UnicodeDecodeError) as e:
        print(f"cannot read: {e}", file=sys.stderr)
        return 2
    result = check(note_text, spec_text, args[0])
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
