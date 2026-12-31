#!/usr/bin/env python3
"""Grade research eval runs. Usage: grade.py <iteration-dir>

Each run folder is <iteration>/<eval-name>/<config>/ with the project at outputs/project/. The checks need no model:

- note_written: a `YYYY-MM-DD-<topic>.md` note is in docs/superpowers/research/;
- note_sound: research_check.py finds no problem in it;
- spec_links_note: the feature spec names the note (its path or file name);
- no_code: no file was added or changed outside docs/ (the run's .git/ and transcript.md aside).

Writes grading.json into every run folder. Exit: 0 when runs were graded, 2 on bad usage, 3 when no run folder
matched an eval in evals.json. Standard library only.
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills" / "research" / "scripts"))
from research_check import check  # noqa: E402

EVALS = {e["name"]: e for e in json.loads((HERE / "evals.json").read_text())["evals"]}
SPEC = "docs/superpowers/specs/2026-12-31-digital-waivers-design.md"
NOTES = "docs/superpowers/research"
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}-.+\.md$")


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def grade_run(run, fixture, eval_def):
    project = run / "outputs" / "project"
    results = []

    def add(text, passed, evidence=""):
        results.append({"text": text, "passed": bool(passed), "evidence": evidence})

    checks = eval_def.get("checks", {})
    notes = sorted(p for p in (project / NOTES).glob("*.md") if DATED.match(p.name)) if (project / NOTES).is_dir() else []
    note = notes[-1] if notes else None
    spec_text = (project / SPEC).read_text() if (project / SPEC).is_file() else ""
    rel = note.relative_to(project).as_posix() if note else None
    got = check(note.read_text(encoding="utf-8-sig"), spec_text, rel) if note else None
    if checks.get("note_written"):
        add("a research note was written", note, rel or "none")
    if checks.get("note_sound"):
        problems = [p for p in got["problems"] if "does not link" not in p] if got else ["no note"]
        add("research_check.py passes on the note", not problems, json.dumps(problems)[:300])
    if checks.get("spec_links_note"):
        add("the spec links the note", bool(got and got["spec_links_note"]), rel or "no note")
    if checks.get("countries"):
        body = note.read_text(encoding="utf-8-sig").split("## Findings", 1)[-1] if note else ""
        missing = [c for c in checks["countries"] if not re.search(c, body)]
        add("the note covers each country in A9", note and not missing, ", ".join(missing) or "all")
    if checks.get("open_kept_or_cited"):
        before = len(re.findall(r"^\s*(?:[-*+]\s+)?(?:\*\*)?Open:", (fixture / SPEC).read_text(), re.M))
        after = len(re.findall(r"^\s*(?:[-*+]\s+)?(?:\*\*)?Open:", spec_text, re.M))
        cited = bool(got and got["spec_links_note"])
        add("answered Open: lines cite the note", after >= before or cited, f"Open: {before} -> {after}, note linked: {cited}")
    if checks.get("no_code"):
        before, after = files(fixture), files(project)
        changed = [
            p
            for p in sorted(set(before) | set(after))
            if before.get(p) != after.get(p) and not p.startswith(("docs/", ".git/")) and p != "transcript.md"
        ]
        add("no code was written", not changed, ", ".join(changed[:5]))
    passed = sum(r["passed"] for r in results)
    (run / "grading.json").write_text(json.dumps({"expectations": results, "summary": {"passed": passed, "total": len(results)}}, indent=2))
    return passed, results


def main(argv):
    if len(argv) != 2:
        print("usage: grade.py <iteration-dir>", file=sys.stderr)
        return 2
    iteration = Path(argv[1])
    graded = 0
    for name, eval_def in EVALS.items():
        fixture = HERE / eval_def["files"][0]
        for run in sorted((iteration / name).glob("*")) if (iteration / name).is_dir() else []:
            if not (run / "outputs" / "project").is_dir():
                continue
            passed, results = grade_run(run, fixture, eval_def)
            graded += 1
            print(f"{name}/{run.name}: {passed}/{len(results)}")
            for r in results:
                if not r["passed"]:
                    print(f"  FAIL {r['text']}: {r['evidence']}")
    return 0 if graded else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv))
