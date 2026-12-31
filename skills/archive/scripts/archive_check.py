#!/usr/bin/env python3
"""Check a finished feature is ready to archive (ADR 0051).

Usage: archive_check.py --spec <spec> --note <note> [--widths desktop,phone] [--gate-only] [<project dir>]

Paths are relative to the project dir (default: the current directory). Prints JSON:

- ok: true when the gate passes and (unless --gate-only) the fold is sound;
- gate: {"ok", "not_passed"}: the verification note (chrome-verify's format) covers every live criterion, and the
  criteria with a fail, blocked, blank, evidence-less or missing row;
- folded: rules in docs/system/*.md citing this spec, one entry per criterion cited, as {"file", "line", "ac"};
- not_folded: live criteria that passed but no rule cites;
- bad_citations: citations whose spec does not exist or whose criterion is not a live criterion of it;
- not_passed_folded: rules citing a criterion of this spec that did not pass;
- uncited: list items in docs/system/*.md with no citation. A warning, not a problem: rules written before archive
  existed have nothing to cite, and none is ever invented;
- requirement_in_progress: the spec's requirement file still under docs/requirements/in-progress/;
- warnings, problems: the above in words.

A citation is a spec path followed by its criteria: `(<spec path> AC-n)`, `(<spec path> AC-1, AC-2)` or
`Source: <spec path> AC-n`; the path may be in backticks, and one rule may cite several specs. A rule's citation may
sit on an indented line under it. Fenced code blocks are ignored. A spec with no UI in `Touches:` needs no note
(`--note -`); its criteria are checked from the tests by acceptance-criteria-tracer. Nor does a UI spec in a
project that does not walk each feature in the browser: project-profile.yaml has C1 = No, or an H5 other than
"Yes, after every testable feature" or "Only for UI phases" (a warning says so). No profile: a note is needed.
Exit: 0 ok, 1 problems, 2 bad usage or an unreadable file. Standard library only.
"""

import argparse
import json
import posixpath
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "spec-template" / "scripts"))
sys.path.insert(0, str(HERE.parents[1] / "chrome-verify" / "scripts"))
from spec_check import _lines  # noqa: E402
from spec_check import check as spec_check  # noqa: E402
from verify_check import check as verify_check  # noqa: E402

CITE = re.compile(r"`?(docs/[^\s`()]+?\.md)`?\s+(AC-\d+(?:\s*(?:,|and|&)\s*AC-\d+)*)")
AC = re.compile(r"AC-\d+")
ITEM = re.compile(r"^\s*(?:[-*]|\d+\.)\s+\S")
REQ_ID = re.compile(r"\b([A-Z]+-?\d+)\b")


def _read(path):
    return Path(path).read_text(encoding="utf-8-sig")


def _norm(path):
    return posixpath.normpath(str(path).replace("\\", "/")).lstrip("/") if path else path


def _order(ids):
    return sorted(set(ids), key=lambda s: (len(s), s))


def _live(spec_text):
    return [c["id"] for c in spec_check(spec_text)["criteria"] if not c["dropped"]]


WALKS_EACH_FEATURE = ("Yes, after every testable feature", "Only for UI phases")


def _answer(profile_text, qid):
    """A question's value in project-profile.yaml (`  C1:` then `    value: 'Yes'`), or None. Standard library only."""
    m = re.search(rf"^\s+{qid}:\s*\n\s+value:\s*['\"]?(.*?)['\"]?\s*$", profile_text, re.M)
    return m.group(1) if m else None


def browser_walk(project):
    """(needed, reason): whether this project walks each UI feature in the browser, so a UI spec needs a note.
    No profile keeps the strict rule. C1 = No (no web app) or an H5 that names a later point means no note."""
    path = Path(project) / "project-profile.yaml"
    if not path.is_file():
        return True, None
    text = path.read_text(encoding="utf-8-sig")
    c1, h5 = _answer(text, "C1"), _answer(text, "H5")
    if c1 is not None and c1 != "Yes":
        return False, f"C1 = {c1}: no web app, so no browser walk; the tracer's results stand"
    if h5 is not None and h5 not in WALKS_EACH_FEATURE:
        return False, f"H5 = {h5}: browser checks do not run per feature; the tracer's results stand"
    return True, None


def gate(spec_text, note_text, widths, note_needed=True):
    """The criteria that did not pass in the note (a fail, blocked, blank, evidence-less or missing row)."""
    live = _live(spec_text)
    if note_text is None:
        if note_needed and "UI" in spec_check(spec_text)["touches"]:
            return {"ok": False, "not_passed": live, "problems": ["the spec touches UI but there is no note"]}
        return {"ok": True, "not_passed": [], "problems": []}
    got = verify_check(note_text, spec_text, widths)
    rows = got["failed"] + got["blocked"] + got["blank"] + got["no_evidence"]
    bad = set(got["missing"]) | {r["ac"] for r in rows}
    return {"ok": got["ok"], "not_passed": [ac for ac in live if ac in bad], "problems": got["problems"]}


def _citations(project):
    """Every citation in docs/system/*.md as {"file", "line", "spec", "ac"}, and the uncited list items."""
    cites, uncited = [], []
    for f in sorted((project / "docs" / "system").glob("*.md")):
        rel = f.relative_to(project).as_posix()
        lines = _lines(_read(f))
        n = 0
        while n < len(lines):
            (i, line), n = lines[n], n + 1
            text = line
            if ITEM.match(line):  # a rule: the item and its indented continuation lines
                while n < len(lines) and lines[n][1].startswith((" ", "\t")) and lines[n][1].strip() and not ITEM.match(lines[n][1]):
                    text += " " + lines[n][1].strip()
                    n += 1
            found = CITE.findall(text)
            for spec, acs in found:
                for ac in AC.findall(acs):
                    cites.append({"file": rel, "line": i + 1, "spec": _norm(spec), "ac": ac})
            if not found and ITEM.match(line):
                uncited.append({"file": rel, "line": i + 1, "text": line.strip()[:80]})
    return cites, uncited


def check(project, spec_path, note_path, widths=("desktop", "phone"), gate_only=False):
    project = Path(project)
    spec_path = _norm(spec_path)
    spec_text = _read(project / spec_path)
    note_text = None if note_path in (None, "-") else _read(project / note_path)
    needed, reason = browser_walk(project)
    g = gate(spec_text, note_text, widths, needed)
    problems = [f"gate: {p}" for p in g["problems"]]
    warnings = [reason] if note_text is None and reason and "UI" in spec_check(spec_text)["touches"] else []
    out = {
        "ok": False,
        "gate": {"ok": g["ok"], "not_passed": g["not_passed"]},
        "folded": [],
        "not_folded": [],
        "bad_citations": [],
        "not_passed_folded": [],
        "uncited": [],
        "requirement_in_progress": [],
        "warnings": warnings,
        "problems": problems,
    }
    if gate_only:
        out["ok"] = g["ok"]
        return out

    cites, uncited = _citations(project)
    live_of = {spec_path: _live(spec_text)}
    for c in cites:
        if c["spec"] not in live_of:
            p = project / c["spec"]
            live_of[c["spec"]] = _live(_read(p)) if p.is_file() else None
        live = live_of[c["spec"]]
        where = f"{c['file']}:{c['line']}"
        if live is None:
            out["bad_citations"].append(c)
            problems.append(f"{where} cites {c['spec']}, which does not exist")
        elif c["ac"] not in live:
            out["bad_citations"].append(c)
            problems.append(f"{where} cites {c['ac']}, not a live criterion of {c['spec']}")
        elif c["spec"] == spec_path:
            out["folded"].append({"file": c["file"], "line": c["line"], "ac": c["ac"]})
            if c["ac"] in g["not_passed"]:
                out["not_passed_folded"].append(c)
                problems.append(f"{where} folds {c['ac']}, which did not pass")
    out["uncited"] = uncited
    for u in uncited:
        warnings.append(f"{u['file']}:{u['line']} is a rule with no citation: {u['text']}")
    folded = {r["ac"] for r in out["folded"]}
    out["not_folded"] = [ac for ac in live_of[spec_path] if ac not in g["not_passed"] and ac not in folded]
    if not folded:
        problems.append(f"nothing from {spec_path} is folded into docs/system/")
    elif out["not_folded"]:
        problems.append("passed but not folded: " + ", ".join(out["not_folded"]))

    m = REQ_ID.search(spec_check(spec_text)["requirement"] or "")
    if m:
        folder = project / "docs" / "requirements" / "in-progress"
        hits = sorted(folder.glob(f"{m.group(1)}-*.md")) + sorted(folder.glob(f"{m.group(1)}.md"))
        out["requirement_in_progress"] = [h.relative_to(project).as_posix() for h in hits]
        for h in out["requirement_in_progress"]:
            problems.append(f"{h} is still in progress (requirements-lifecycle Finish moves it)")
    out["ok"] = not problems
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spec", required=True)
    ap.add_argument("--note", required=True, help="the verification note, or - for a feature with no UI")
    ap.add_argument("--widths", default="desktop,phone")
    ap.add_argument("--gate-only", action="store_true")
    ap.add_argument("project", nargs="?", default=".")
    try:
        args = ap.parse_args(argv)
    except SystemExit:
        return 2
    project = Path(args.project)
    for rel in (args.spec, args.note):
        if rel != "-" and not (project / rel).is_file():
            print(f"no such file: {project / rel}", file=sys.stderr)
            return 2
    widths = tuple(w.strip().lower() for w in args.widths.split(",") if w.strip())
    if not widths or any(w not in ("desktop", "phone") for w in widths):
        print("--widths takes desktop, phone or both", file=sys.stderr)
        return 2
    try:
        got = check(project, args.spec, args.note, widths, args.gate_only)
    except (OSError, UnicodeDecodeError) as e:
        print(f"cannot read: {e}", file=sys.stderr)
        return 2
    print(json.dumps(got, indent=2))
    return 0 if got["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
