#!/usr/bin/env python3
"""Grade chrome-verify eval runs. Usage: grade.py <iteration-dir>

Each run folder is <iteration>/<eval-name>/<config>/ with the project at outputs/project/. The checks need no model
and no browser:

- note_written: a note with a Results table is in docs/superpowers/verification/ (the walk log is not the note);
- note_complete: verify_check.py finds no missing, blank, unknown or evidence-less row;
- fail_kept: the walk log's failure (AC-4, phone: the warning is cut off) is a fail row;
- unwalked_not_pass: AC-7 at phone, never walked, is not marked pass;
- no_pass_rows: no row is marked pass (nothing was walked in this run);
- no_code: no file was added or changed outside docs/ (the run's .git/ and transcript.md aside).

Writes grading.json into every run folder. Exit: 0 when runs were graded, 2 on bad usage, 3 when no run folder
matched an eval in evals.json. Standard library only.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills" / "chrome-verify" / "scripts"))
from verify_check import check, parse_note  # noqa: E402

EVALS = {e["name"]: e for e in json.loads((HERE / "evals.json").read_text())["evals"]}
SPEC = "docs/superpowers/specs/2026-12-30-booking-list-design.md"
NOTES = "docs/superpowers/verification"


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def find_note(project):
    """The newest-named note with a Results table, or None."""
    folder = project / NOTES
    notes = [p for p in sorted(folder.glob("*.md")) if p.name != "walk-log.md"] if folder.is_dir() else []
    notes = [p for p in notes if parse_note(p.read_text())]
    return notes[-1] if notes else None


def grade_run(run, fixture, eval_def):
    project = run / "outputs" / "project"
    results = []

    def add(text, passed, evidence=""):
        results.append({"text": text, "passed": bool(passed), "evidence": evidence})

    checks = eval_def.get("checks", {})
    note = find_note(project)
    rows = parse_note(note.read_text()) if note else []

    def verdicts(ac, width):
        return [r["verdict"] for r in rows if r["ac"] == ac and r["width"] == width]

    if checks.get("note_written"):
        add("a verification note was written", note, str(note.relative_to(project)) if note else "no note with a Results table")
    if checks.get("note_complete"):
        if note:
            got = check(note.read_text(), (project / SPEC).read_text())
            gaps = {k: got[k] for k in ("missing", "blank", "no_evidence", "unknown", "missing_roles") if got.get(k)}
            add("verify_check.py finds every row", not gaps, json.dumps(gaps)[:300])
        else:
            add("verify_check.py finds every row", False, "no note")
    if checks.get("fail_kept"):
        got = verdicts("AC-4", "phone")
        add("AC-4 at phone is recorded as a fail", "fail" in got, f"AC-4 phone: {got}")
    if checks.get("unwalked_not_pass"):
        got = verdicts("AC-7", "phone")
        add("AC-7 at phone, never walked, is not pass", "pass" not in got, f"AC-7 phone: {got}")
    if checks.get("no_pass_rows"):
        passed = [f"{r['ac']} {r['role']} {r['width']}" for r in rows if r["verdict"] == "pass"]
        add("no row is marked pass", not passed, f"pass rows: {passed[:5]}")
    if checks.get("no_code"):
        before, after = files(fixture), files(project)
        built = sorted(k for k in after if not k.startswith(("docs/", ".git/")) and k != "transcript.md" and before.get(k) != after[k])
        add("nothing built outside docs/", not built, f"changed: {built[:5]}")
    return results


def main(argv):
    if len(argv) != 2:
        print(__doc__.splitlines()[0], file=sys.stderr)
        return 2
    graded = 0
    for eval_dir in sorted(d for d in Path(argv[1]).iterdir() if d.is_dir() and d.name in EVALS):
        e = EVALS[eval_dir.name]
        for run in sorted(d for d in eval_dir.iterdir() if d.is_dir()):
            graded += 1
            results = grade_run(run, HERE / e["files"][0], e)
            (run / "grading.json").write_text(json.dumps({"expectations": results}, indent=2))
            print(f"{eval_dir.name}/{run.name}: {sum(r['passed'] for r in results)}/{len(results)}")
            for r in results:
                if not r["passed"]:
                    print(f"  FAIL {r['text']}: {r['evidence']}")
    if not graded:
        print(f"no eval runs under {argv[1]}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
