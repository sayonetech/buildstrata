#!/usr/bin/env python3
"""Check a feature spec against ADR 0049 and list its acceptance criteria.

Usage: spec_check.py <spec.md>

Prints one line of JSON and exits 0 when the spec is complete, 1 when it has
problems, 2 on bad usage or an unreadable file (message on stderr):

  {"ok": false, "requirement": "requirements R4", "touches": ["UI", "API"],
   "criteria": [{"id": "AC-1", "form": "gwt", "text": "...", "dropped": false}],
   "open": ["Open: ..."], "problems": ["no Copy section (Touches: UI)"]}

form is "gwt" (Given/When/Then), "ears" (one EARS sentence) or null (dropped, or
neither). "open" lists `Open:` lines (anywhere outside code spans) and lines starting `open:`; a `TBD`
(upper case) is reported in problems as "placeholder left: TBD". Real copy that holds such text goes in
backticks. Lines inside fenced code blocks are ignored. Standard library only.
"""

import json
import re
import sys

TOUCHES = {"ui": "UI", "api": "API", "data": "data", "ai": "AI", "none": "none"}
ALWAYS = ("Requirement", "Acceptance criteria", "Roles", "Compliance")
WHEN = {"UI": ("States", "Copy"), "AI": ("Eval plan",)}
EARS_START = {"the", "when", "while", "if", "where"}

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
CRITERION = re.compile(r"^(?:\*\*|__)?AC-(\d+)(?:\*\*|__)?(?=[\s:(.)]|$)(.*)$")
DROPPED = re.compile(r"^\(dropped:[^)]*\)", re.IGNORECASE)
BARE_AC = re.compile(r"^(?:\*\*|__)?(AC-\d+)\b")
OPEN = re.compile(r"(?<![\w\"-])Open:")
CODE_SPAN = re.compile(r"`[^`]*`")
# The requirement's first line names its id: "requirements R4" anywhere in it, a tracker key or REQ-<n> opening it
# (after an optional "ID:"), or an issue link anywhere or an issue number (a bug fix: "Bug fix for #45").
REQ_KEYWORD = re.compile(r"\brequirements\s+[A-Za-z]*\d[\w.-]*", re.IGNORECASE)
# An id opening the line: a tracker key or REQ-<n> ("PROJ-12 ..."), or a bare id followed by a colon ("R4: ...").
# Standards that look like keys ("UTF-8", "ISO-8601") are not ids.
REQ_KEY_START = re.compile(r"^(?:[-*+>]\s*)*(?:ID:\s*)?(?!(?:UTF|ISO|IEC|RFC|SHA|MD|UTC|GMT)-)([A-Z][A-Z0-9]*-\d+\b|[A-Z]+\d+(?=:))")
ISSUE_URL = re.compile(r"https?://\S+/issues/\d+")
# "#45" opens the line, sits in brackets ("(#45)", "[#45]"), or follows a word that names an issue ("Bug fix for #45",
# "Fixes #45", "Reported in #45"); "#1 priority" is not one.
ISSUE_NUM = re.compile(r"(?:^|[(\[]|\b(?:issue|bug|fix|fixes|fixed|closes|resolves|for|see|in)\s+)(#\d+)\b", re.IGNORECASE)
OPEN_START = re.compile(r"^(?:(?:[-*+>|]|\d+[.)]|\[[ xX]\])\s*)*(open:)", re.IGNORECASE)
TBD = re.compile(r"\bTBD\b")
MARKER = re.compile(r"^(?:\[[ xX]\]\s*)?`?(AC-\d+)`?")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def _plain(text):
    """Text without emphasis markers."""
    text = text.replace("*", "")
    return re.sub(r"(?<!\w)_+|_+(?!\w)", "", text).strip()


def _lines(text):
    """The spec's lines outside fenced code blocks, as (index, line)."""
    out, fence = [], None
    for i, line in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n")):
        line = line.rstrip()
        m = FENCE.match(line)
        if m:
            run = m.group(1)
            if fence is None:
                fence = run
            elif run[0] == fence[0] and len(run) >= len(fence) and not line.strip()[len(run) :].strip():
                fence = None
            continue
        if fence is None:
            out.append((i, line))
    return out


def _section_name(title):
    title = _plain(title).replace("`", "")
    title = re.sub(r"^\d+(?:\.\d+)*[.)]?\s+", "", title)
    return title.rstrip(":").strip().lower()


def _sections(lines):
    """Map lower-case section name -> its body lines (first such heading wins)."""
    heads = []
    for pos, (_, line) in enumerate(lines):
        m = HEADING.match(line)
        if m:
            heads.append((pos, len(m.group(1)), _section_name(m.group(2))))
    sections = {}
    for n, (pos, level, name) in enumerate(heads):
        end = len(lines)
        for later_pos, later_level, _ in heads[n + 1 :]:
            if later_level <= level:
                end = later_pos
                break
        sections[name] = sections.get(name, []) + [line for _, line in lines[pos + 1 : end]]  # repeated headings merge
    return sections


def _touches(lines, problems):
    for _, line in lines:
        plain = re.sub(r"^[-*+]\s+", "", _plain(line))
        if plain.lower().startswith("touches:"):
            raw = plain[len("touches:") :].replace("`", "").strip().rstrip(".")
            values = [v.strip() for v in raw.split(",") if v.strip()]
            if not values:
                problems.append("Touches: line has no values")
            found = []
            for v in values:
                canon = TOUCHES.get(v.lower())
                if canon is None:
                    problems.append(f"unknown Touches: value {v}")
                elif canon not in found:
                    found.append(canon)
            if "none" in found and len(found) > 1:
                problems.append("Touches: none with other values")
            return found
    problems.append("no Touches: line")
    return []


def _form(text):
    plain = _plain(text).lower()
    given = re.search(r"\bgiven\b", plain)
    if given:
        when = re.compile(r"\bwhen\b").search(plain, given.end())
        if when and re.compile(r"\bthen\b").search(plain, when.end()):
            return "gwt"
    first = re.match(r"\W*(\w+)", plain)
    shall = re.search(r"\bshall\b", plain)
    if first and shall and first.group(1) in EARS_START:
        if first.group(1) != "if" or re.search(r"\bthen\b", plain[: shall.start()]):
            return "ears"
    return None


def _criteria(body, problems):
    items, current, indent, notes = [], None, 0, False
    for line in body:
        item = ITEM.match(line)
        content = MARKER.sub(r"\1", item.group(1).strip()) if item else ""
        depth = len(line) - len(line.lstrip())
        bare = BARE_AC.match(line.strip())
        if HEADING.match(line):
            current, notes = None, True  # a list under a sub-heading is notes until an AC item
        elif item and (current is None or depth <= indent):
            current, indent = None, depth
            m = CRITERION.match(content)
            if m:
                current, notes = [int(m.group(1)), m.group(2)], False
                items.append(current)
            elif not notes:
                problems.append(f"criterion not numbered: {_plain(item.group(1))}")
        elif current is not None and line.strip() and (depth > indent or not (item or bare)):
            nested = CRITERION.match(content) if item else None
            if nested:
                problems.append(f"AC-{nested.group(1)} is not a top-level list item")
            current[1] += " " + (item.group(1).strip() if item else line.strip())  # wrapped or nested line
        else:
            current = None
            bare = BARE_AC.match(line.strip())
            if bare:
                problems.append(f"{bare.group(1)} is not a list item")
    criteria = []
    for number, rest in items:
        rest = rest.strip().lstrip(":*_.) ").strip()
        dropped = bool(DROPPED.match(rest))
        text = rest
        criteria.append({"id": f"AC-{number}", "form": None if dropped else _form(text), "text": text, "dropped": dropped})
    return criteria


def check(text):
    """Check a spec's text. Returns the dict described in the module docstring."""
    lines = _lines(text)
    problems = []
    touches = _touches(lines, problems)
    sections = _sections(lines)

    needed = [(name, "") for name in ALWAYS]
    for value, names in WHEN.items():
        if value in touches:
            needed += [(name, f" (Touches: {value})") for name in names]
    for name, why in needed:
        if name.lower() not in sections:
            problems.append(f"no {name} section{why}")
        elif not any(line.strip() for line in sections[name.lower()]):
            problems.append(f"empty {name} section")

    requirement = None
    if "requirement" in sections:
        body = [line for line in sections["requirement"] if line.strip()]
        body = [line for line in body if not _plain(line).lower().startswith("touches:")]
        first = LINK.sub(r"\1", _plain(body[0]) if body else "")
        m = REQ_KEYWORD.search(first) or REQ_KEY_START.match(first) or ISSUE_URL.search(first) or ISSUE_NUM.search(first)
        if m:
            grouped = m.re in (REQ_KEY_START, ISSUE_NUM)
            requirement = (m.group(1) if grouped else m.group(0)).rstrip(".,;:)")
        else:
            problems.append("Requirement names no id")

    criteria = _criteria(sections.get("acceptance criteria", []), problems)
    if "acceptance criteria" in sections and not criteria:
        problems.append("no acceptance criteria")
    numbers = [int(c["id"][3:]) for c in criteria]
    if numbers and numbers != list(range(1, len(numbers) + 1)):
        found = ", ".join(str(n) for n in numbers)
        problems.append(f"criteria numbered {found}, expected 1..{len(numbers)}")
    for c in criteria:
        if not c["dropped"] and c["form"] is None:
            problems.append(f"{c['id']} is neither Given/When/Then nor an EARS sentence")

    open_points = []
    for _, line in lines:
        plain = _plain(CODE_SPAN.sub("", line))
        start = OPEN_START.match(plain)
        m = OPEN.search(plain)
        if start or m:
            point = plain[start.start(1) if start else m.start() :].rstrip(" |")
            open_points.append(point)
            problems.append(f"open point left: {point}")
        if TBD.search(plain):
            problems.append("placeholder left: TBD")

    return {
        "ok": not problems,
        "requirement": requirement,
        "touches": touches,
        "criteria": criteria,
        "open": open_points,
        "problems": problems,
    }


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: spec_check.py <spec.md>", file=sys.stderr)
        return 2
    try:
        with open(args[0], encoding="utf-8-sig") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as e:
        print(f"spec_check.py: cannot read {args[0]}: {e}", file=sys.stderr)
        return 2
    result = check(text)
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
