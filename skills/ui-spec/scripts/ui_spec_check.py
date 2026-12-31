#!/usr/bin/env python3
"""Check a feature's UI spec against its spec.

Usage: ui_spec_check.py <YYYY-MM-DD-topic-ui-spec.md> --spec <spec.md>

Prints JSON:

- ok: true when there are no problems;
- screens: the `## Screen: <name>` sections, in order;
- missing_headings: [{"screen", "heading"}] for each of Layout, Components, States, Accessibility a screen lacks
  (as `### <heading>`);
- no_source: screens with no `Source:` line (a frame link, a design artifact, the prototype path, or MASTER.md);
- no_criteria: screens with no `Criteria:` line;
- unknown_ac: [{"screen", "ac"}] for a cited criterion that is not a live criterion of the spec;
- open: `Open:` lines left (gray areas are settled before approval);
- restated_copy: quoted text from the spec's Copy or States written out again (cite it instead);
- problems: all of the above in words, plus a file name that does not end in `-ui-spec.md`.

Fenced code blocks are ignored. Exit: 0 ok, 1 problems, 2 bad usage. Standard library only.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "spec-template" / "scripts"))
from spec_check import CODE_SPAN, OPEN, _lines, _plain, _sections  # noqa: E402
from spec_check import check as spec_check

HEADINGS = ("Layout", "Components", "States", "Accessibility")
SCREEN = re.compile(r"^##\s+Screen:\s*(.+?)\s*$")
H2 = re.compile(r"^##\s")
H3 = re.compile(r"^###\s+(.+?)\s*$")
FIELD = re.compile(r"^\s*(?:[-*]\s+)?\**(Source|Criteria|Open)\**:\**\s*(.*)$", re.I)
AC = re.compile(r"\bAC-(\d+)\b")
QUOTED = re.compile(r"[\"\u201c\u2018']([^\"\u201c\u201d\u2018\u2019]{6,}?)[\"\u201d\u2019']")
PLACEHOLDER = re.compile(r"^[(\[]?\s*(?:who,?\s*date|tbd|todo|tbc|\.\.\.|-+|n/?a)\s*[)\]]?$", re.I)


def _screens(lines):
    """[(name, body lines)] for each `## Screen:` section."""
    out, cur = [], None
    for _, line in lines:
        m = SCREEN.match(line)
        if m:
            cur = (_plain(m.group(1)), [])
            out.append(cur)
        elif H2.match(line):
            cur = None
        elif cur is not None:
            cur[1].append(line)
    return out


def _spec_copy(spec_text):
    sections = _sections(_lines(spec_text))
    found = []
    for name in ("copy", "states"):
        for line in sections.get(name, []):
            found += QUOTED.findall(line)
    return found


def _norm(text):
    return re.sub(r"[\s.!?\u2026]+$", "", " ".join(text.split())).lower()


def check(ui_text, spec_text, name=None):
    problems = []
    spec = spec_check(spec_text)
    live = {c["id"] for c in spec["criteria"] if not c["dropped"]}
    lines = _lines(ui_text)
    screens = _screens(lines)
    out = {
        "ok": False,
        "screens": [s for s, _ in screens],
        "missing_headings": [],
        "no_source": [],
        "no_criteria": [],
        "unknown_ac": [],
        "open": [],
        "restated_copy": [],
        "problems": problems,
    }
    if name is not None and not name.endswith("-ui-spec.md"):
        problems.append(f"the file name {name!r} does not end in -ui-spec.md")
    if not screens:
        problems.append("no `## Screen: <name>` sections")
    if not live:
        problems.append("the spec has no live acceptance criteria (spec_check.py: " + "; ".join(spec["problems"]) + ")")
    for screen, body in screens:
        heads, current = {}, None
        for b in body:
            m = H3.match(b)
            if m:
                current = _plain(m.group(1)).rstrip(":").lower()
                heads[current] = False
            elif current is not None and b.strip():
                heads[current] = True
        for h in HEADINGS:
            if not heads.get(h.lower()):
                out["missing_headings"].append({"screen": screen, "heading": h})
                problems.append(f"screen {screen!r} has no ### {h}, or it is empty")
        fields = {}
        for b in body:
            m = FIELD.match(b)
            if m:
                fields.setdefault(m.group(1).lower(), []).append(m.group(2).strip())
        sources = [s for s in fields.get("source", []) if s and not PLACEHOLDER.match(s)]
        if not sources:
            out["no_source"].append(screen)
            problems.append(f"screen {screen!r} has no Source: line naming its design source")
        cited = [f"AC-{n}" for value in fields.get("criteria", []) for n in AC.findall(value)]
        if not cited:
            out["no_criteria"].append(screen)
            problems.append(f"screen {screen!r} has no Criteria: line citing a criterion")
        for ac in cited:
            if ac not in live:
                out["unknown_ac"].append({"screen": screen, "ac": ac})
                problems.append(f"screen {screen!r} cites {ac}, not a live criterion of the spec")
    for _, line in lines:
        plain = _plain(CODE_SPAN.sub("", line))
        m = OPEN.search(plain)
        if m:
            point = plain[m.end() :].strip(" |")
            out["open"].append(point)
            problems.append(f"Open: {point}")
    quoted = set()
    for _, line in lines:
        quoted.update(_norm(q) for q in QUOTED.findall(line))
    for quote in _spec_copy(spec_text):
        if _norm(quote) in quoted:  # naming a button is fine; writing its text out again in quotes is not
            out["restated_copy"].append(quote)
            problems.append(f"restates the spec's copy {quote!r}: cite it (spec Copy or States) instead")
    out["ok"] = not problems
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ui_spec")
    ap.add_argument("--spec", required=True)
    try:
        args = ap.parse_args(argv)
    except SystemExit:
        return 2
    for p in (args.ui_spec, args.spec):
        if not Path(p).is_file():
            print(f"no such file: {p}", file=sys.stderr)
            return 2
    try:
        ui_text = Path(args.ui_spec).read_text(encoding="utf-8-sig")
        spec_text = Path(args.spec).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        print(f"cannot read: {e}", file=sys.stderr)
        return 2
    got = check(ui_text, spec_text, Path(args.ui_spec).name)
    print(json.dumps(got, indent=2))
    return 0 if got["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
