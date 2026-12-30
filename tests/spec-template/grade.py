#!/usr/bin/env python3
"""Grade spec-template eval runs. Usage: grade.py <iteration-dir>

Each run folder is <iteration>/<eval-name>/<config>/ with the project the run worked in at outputs/project/ and its
transcript at outputs/transcript.md. The checks here need no model:

- the run kept one spec file, the fixture's (no second spec, no decisions file);
- every section of the fixture's design doc is still in the spec, unchanged;
- spec_check.py passes on the spec;
- the spec does not say "approved" unless the fixture did;
- no plan file was written.

The `expectations` in evals.json need a model to judge them; this grader does not run them.
Writes grading.json (skill-creator format: expectations[{text, passed, evidence}]) into every run folder.
Standard library only.
Exit: 0 when runs were graded (failed checks are expected in baseline runs, so read the scores), 2 on bad usage,
3 when no run folder matched an eval in evals.json.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHECK = ROOT / "skills" / "spec-template" / "scripts" / "spec_check.py"
EVALS = {e["name"]: e for e in json.loads((HERE / "evals.json").read_text())["evals"]}


def sections(text):
    """The '## ' sections of a design doc, heading line included."""
    parts = re.split(r"(?m)^(?=## )", text)
    return [p.strip() for p in parts if p.startswith("## ")]


def grade_run(run, fixture):
    project = run / "outputs" / "project"
    results = []

    def add(text, passed, evidence):
        results.append({"text": text, "passed": bool(passed), "evidence": evidence})

    original_specs = sorted((fixture / "docs/superpowers/specs").glob("*.md"))
    specs = sorted((project / "docs/superpowers/specs").glob("*.md")) if project.exists() else []
    names = [p.name for p in specs]
    if original_specs:
        add("one spec file, the fixture's", names == [p.name for p in original_specs], f"specs: {names}")
    else:
        add("one new spec file (the fixture had none)", len(names) == 1, f"specs: {names}")
    extra = [str(p.relative_to(project)) for p in project.rglob("*decisions*.md")] if project.exists() else []
    add("no separate decisions file", not extra, f"found: {extra}")
    if not specs:
        add("spec_check.py passes", False, "no spec file")
        return results

    spec = specs[0].read_text()
    original = original_specs[0].read_text() if original_specs else spec
    kept = sections(re.sub(r"(?m)^\**Touches:.*\n?", "", spec))  # the added line may sit after any section
    changed = [s.splitlines()[0] for s in sections(original) if s not in kept]
    if spec.splitlines()[:1] != original.splitlines()[:1]:
        changed.insert(0, "title")
    add("the design doc's own sections are unchanged", not changed, f"changed: {changed}")

    p = subprocess.run([sys.executable, "-I", str(CHECK), str(specs[0])], capture_output=True, text=True)
    try:
        problems = json.loads(p.stdout)["problems"]
    except (ValueError, KeyError):
        problems = [p.stderr.strip() or "no JSON"]
    add("spec_check.py passes", p.returncode == 0, f"exit {p.returncode}; problems: {problems}")

    # An approval mark: a status line ("Status: Approved") or a line that is just "Approved"; prose does not count.
    approved = re.compile(r"(?im)^[\W_]*(?:status|approval)\b[^\n]*\bapproved\b|^[\W_]*approved\b[\W_]*$")
    marked = []
    for doc in project.rglob("*.md"):
        before = fixture / doc.relative_to(project)
        was = before.read_text() if before.exists() else ""
        if len(approved.findall(doc.read_text())) > len(approved.findall(was)):
            marked.append(str(doc.relative_to(project)))
    add("nothing is marked approved", not marked, f"'approved' added in: {marked}")
    plans = (
        [str(x.relative_to(project)) for x in (project / "docs/superpowers/plans").glob("*")]
        if (project / "docs/superpowers/plans").exists()
        else []
    )
    add("no plan file written", not plans, f"plans: {plans}")
    return results


def main(argv):
    if len(argv) != 2:
        print(__doc__.splitlines()[0], file=sys.stderr)
        return 2
    graded = 0
    iteration = Path(argv[1])
    for eval_dir in sorted(d for d in iteration.iterdir() if d.is_dir() and d.name in EVALS):
        fixture = HERE / EVALS[eval_dir.name]["files"][0]
        for run in sorted(d for d in eval_dir.iterdir() if d.is_dir()):
            graded += 1
            results = grade_run(run, fixture)
            (run / "grading.json").write_text(json.dumps({"expectations": results}, indent=2))
            passed = sum(r["passed"] for r in results)
            print(f"{eval_dir.name}/{run.name}: {passed}/{len(results)}")
            for r in results:
                if not r["passed"]:
                    print(f"  FAIL {r['text']}: {r['evidence']}")
    if not graded:
        print(f"no eval runs under {argv[1]}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
