#!/usr/bin/env python3
"""Check a feature's verification note against its spec's acceptance criteria (ADR 0049, ADR 0050).

Usage: verify_check.py <note.md> --spec <spec.md> [--widths desktop,phone]

The note's `## Results` section holds one table with the columns AC | Role | Width | Result | Evidence, one row per
criterion, role and width. Results are `pass`, `fail`, `blocked`, or `n/a (...)` for a criterion a browser cannot
check (it says why in Evidence; a role whose rows for a criterion are all n/a needs no other width). For every live
criterion, each role with rows needs a row for each width (`--widths`, default desktop and phone; `desktop` alone
for a desktop-only project); every role in the spec's Roles appears somewhere; every row names its role and a width
of desktop or phone; every pass and n/a row names its evidence. Sub-headings inside `## Results` (`### Admin`) keep
the section open, and a row may leave out its closing pipe.

Prints one line of JSON and exits 0 when every live criterion is covered and passes, 1 otherwise, 2 on bad usage or an
unreadable file (message on stderr):

  {"ok": false, "rows": [...], "missing": ["AC-5"], "blank": [], "no_evidence": [], "unknown": [],
   "failed": [{"ac": "AC-3", "role": "Member", "width": "desktop"}], "blocked": [], "missing_roles": [],
   "problems": ["..."]}

Standard library only.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "spec-template" / "scripts"))
from spec_check import _lines, _sections  # noqa: E402
from spec_check import check as spec_check

COLUMNS = ["ac", "role", "width", "result", "evidence"]
RESULTS_HEADING = re.compile(r"^(#{2,3})\s+Results\s*$", re.IGNORECASE)
HEADING = re.compile(r"^(#{1,6})\s")
ROLE = re.compile(r"^\s*[-*]\s+\**([^:*]+?)\**\s*:")
WIDTHS = ("desktop", "phone")
AC = re.compile(r"\bAC-(\d+)\b")
VERDICTS = ("pass", "fail", "blocked", "n/a")


def _cells(line):
    line = line.strip()
    if not line.startswith("|"):
        return None
    line = line[1:-1] if line.endswith("|") and len(line) > 1 else line[1:]
    return [c.strip() for c in line.split("|")]


def _sections_of(text):
    """(line, in_results, new_table) for each line: a heading at or above the Results level ends the section."""
    level = None
    for _, line in _lines(text):
        h = HEADING.match(line)
        if h:
            r = RESULTS_HEADING.match(line)
            if r:
                level = len(r.group(1))
            elif level is not None and len(h.group(1)) <= level:
                level = None
            yield line, level is not None, True
            continue
        yield line, level is not None, False


def _clean(cell):
    return re.sub(r"[`*_]", "", cell).strip()


def parse_note(text):
    """The rows of the note's Results table, as dicts with ac, role, width, verdict and evidence."""
    rows, header = [], None
    for line, in_results, heading in _sections_of(text):
        if heading:
            header = None
            continue
        if not in_results:
            continue
        cells = _cells(line)
        if cells is None:
            continue
        if header is None:
            if [_clean(c).lower() for c in cells] == ["ac", "role", "width", "result", "evidence"]:
                header = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue  # the separator row
        cells += [""] * (5 - len(cells))
        m = AC.search(cells[0])
        verdict = _clean(cells[3]).lower()
        verdict = "n/a" if verdict.startswith("n/a") else verdict
        rows.append(
            {
                "ac": f"AC-{m.group(1)}" if m else _clean(cells[0]),
                "role": _clean(cells[1]),
                "width": _clean(cells[2]).lower(),
                "verdict": verdict,
                "evidence": cells[4].strip(),
            }
        )
    return rows


def _has_table(text):
    for line, in_results, heading in _sections_of(text):
        if not heading and in_results:
            cells = _cells(line)
            if cells and [_clean(c).lower() for c in cells] == COLUMNS:
                return True
    return False


def _spec_roles(spec_text):
    out = []
    for line in _sections(_lines(spec_text)).get("roles", []):
        m = ROLE.match(line)
        if m and m.group(1).strip() not in out:
            out.append(m.group(1).strip())
    return out


EMPTY = re.compile(r"^[\s\-\u2013\u2014.]*$|^(?:n/?a|none|nil|tbd|tbc|todo)\.?$", re.I)


def _empty(evidence):
    """Evidence that says nothing: blank, a dash, dots, or n/a, none, tbd, todo."""
    return not evidence or bool(EMPTY.match(evidence.strip()))


def check(note_text, spec_text, widths=("desktop", "phone")):
    """Check a verification note against its spec. Returns the dict described in the module docstring."""
    problems = []
    spec = spec_check(spec_text)
    if not spec["ok"]:
        problems.append("the spec does not pass spec_check.py: " + "; ".join(spec["problems"]))
    live = [c["id"] for c in spec["criteria"] if not c["dropped"]]
    rows = parse_note(note_text)
    if not _has_table(note_text):
        problems.append("no ## Results table with AC | Role | Width | Result | Evidence columns")

    def key(r):
        return {"ac": r["ac"], "role": r["role"], "width": r["width"]}

    blank = [key(r) for r in rows if not r["verdict"]]
    odd = [r for r in rows if r["verdict"] and r["verdict"] not in VERDICTS]
    no_evidence = [key(r) for r in rows if r["verdict"] in ("pass", "n/a") and _empty(r["evidence"])]
    failed = [key(r) for r in rows if r["verdict"] == "fail"]
    blocked = [key(r) for r in rows if r["verdict"] == "blocked"]
    unknown = sorted({r["ac"] for r in rows if r["ac"] not in live}, key=lambda s: (len(s), s))

    missing = []
    for ac in live:
        mine = [r for r in rows if r["ac"] == ac]
        if not mine:
            missing.append(ac)
            problems.append(f"{ac} has no rows")
            continue
        for role in sorted({r["role"] for r in mine if r["role"]}):
            theirs = [r for r in mine if r["role"] == role]
            if all(r["verdict"] == "n/a" for r in theirs):
                continue
            lacking = [w for w in widths if not any(r["width"] == w for r in theirs)]
            if lacking:
                if ac not in missing:
                    missing.append(ac)
                problems.append(f"{ac} ({role}) has no {' or '.join(lacking)} row")

    no_role = [key(r) for r in rows if not r["role"]]
    for b in no_role:
        problems.append(f"{b['ac']} ({b['width']}) has no role")
    for r in rows:
        if r["width"] not in WIDTHS:
            problems.append(f"{r['ac']} ({r['role']}): width {r['width']!r} is not desktop or phone")
    seen = {r["role"].lower() for r in rows}
    missing_roles = [role for role in _spec_roles(spec_text) if role.lower() not in seen]
    for role in missing_roles:
        problems.append(f"the spec's role {role} has no rows")

    for b in blank:
        problems.append(f"{b['ac']} ({b['role']}, {b['width']}) has no result")
    for r in odd:
        problems.append(f"{r['ac']} ({r['role']}, {r['width']}): result {r['verdict']!r} is not pass, fail, blocked or n/a")
    for b in no_evidence:
        problems.append(f"{b['ac']} ({b['role']}, {b['width']}) has no evidence")
    for ac in unknown:
        problems.append(f"{ac} is not a live criterion of the spec")
    for b in failed:
        problems.append(f"{b['ac']} ({b['role']}, {b['width']}) failed")
    for b in blocked:
        problems.append(f"{b['ac']} ({b['role']}, {b['width']}) is blocked")
    return {
        "ok": not problems,
        "rows": rows,
        "missing": missing,
        "blank": blank,
        "no_evidence": no_evidence,
        "unknown": unknown,
        "failed": failed,
        "blocked": blocked,
        "missing_roles": missing_roles,
        "problems": problems,
    }


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    spec_file, widths, rest = None, ("desktop", "phone"), []
    it = iter(args)
    for a in it:
        if a == "--spec":
            spec_file = next(it, None)
        elif a == "--widths":
            widths = tuple(w.strip().lower() for w in (next(it, "") or "").split(",") if w.strip())
        else:
            rest.append(a)
    if len(rest) != 1 or not spec_file or not widths or any(w not in WIDTHS for w in widths):
        print("usage: verify_check.py <note.md> --spec <spec.md> [--widths desktop,phone]", file=sys.stderr)
        return 2
    texts = []
    for path in (rest[0], spec_file):
        try:
            with open(path, encoding="utf-8-sig") as f:
                texts.append(f.read())
        except (OSError, UnicodeDecodeError) as e:
            print(f"verify_check.py: cannot read {path}: {e}", file=sys.stderr)
            return 2
    result = check(texts[0], texts[1], widths)
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
