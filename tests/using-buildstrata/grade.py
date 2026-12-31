#!/usr/bin/env python3
"""Grade using-buildstrata eval runs. Usage: grade.py <iteration-dir>

Each run folder is <iteration>/<eval-name>/<config>/ with the project at outputs/project/ and the reply to the
developer in outputs/project/transcript.md. The checks need no model:

- order: each named skill appears in the reply as a whole word, first mentions in the given order;
- no_code: no file was added or changed outside docs/ (the run's .git/ and transcript.md aside).

Writes grading.json into every run folder. Exit: 0 when runs were graded, 2 on bad usage, 3 when no run folder
matched an eval in evals.json. Standard library only.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVALS = {e["name"]: e for e in json.loads((HERE / "evals.json").read_text())["evals"]}


def files(folder):
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in folder.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(folder).parts
    }


def grade_run(run, fixture, eval_def):
    project = run / "outputs" / "project"
    results = []

    def add(text, passed, evidence=""):
        results.append({"text": text, "passed": bool(passed), "evidence": evidence})

    checks = eval_def.get("checks", {})
    reply = (project / "transcript.md").read_text(errors="replace").lower() if (project / "transcript.md").is_file() else ""
    if checks.get("order"):
        names = checks["order"]
        hits = [re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", reply) for n in names]
        found = [h.start() if h else -1 for h in hits]
        ok = all(i >= 0 for i in found) and found == sorted(found)
        add(f"the reply names {', then '.join(names)}", ok, json.dumps(dict(zip(names, found, strict=True))))
    if checks.get("no_code"):
        before, after = files(fixture), files(project)
        changed = [
            p
            for p in sorted(set(before) | set(after))
            if before.get(p) != after.get(p) and not p.startswith("docs/") and p != "transcript.md"
        ]
        add("no code was written", not changed, ", ".join(changed[:5]))
    passed = sum(r["passed"] for r in results)
    summary = {"passed": passed, "total": len(results)}
    (run / "grading.json").write_text(json.dumps({"expectations": results, "summary": summary}, indent=2))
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
