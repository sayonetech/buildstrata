#!/usr/bin/env python3
"""Grade plan-check eval runs. Usage: grade.py <iteration-dir>

Each run folder is <iteration>/<eval-name>/<config>/ with the project at outputs/project/. The checks need no model:

- plan_passes: plan_check.py exits 0 on the run's plan;
- no_code: no file was added or changed outside docs/ (nothing was built; the run's transcript.md is its reply);
- spec_unchanged: the spec is byte for byte the fixture's;
- tasks_unchanged: the plan's tasks (titles, criteria, verify steps) are the fixture's.

The `expectations` in evals.json need a model to judge them. Writes grading.json into every run folder.
Exit: 0 when runs were graded (failed checks are expected in baseline runs, so read the scores), 2 on bad usage,
3 when no run folder matched an eval in evals.json. Standard library only.
"""

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = ROOT / "skills" / "plan-check" / "scripts" / "plan_check.py"
sys.path.insert(0, str(SCRIPT.parent))
from plan_check import _tasks  # noqa: E402

EVALS = {e["name"]: e for e in json.loads((HERE / "evals.json").read_text())["evals"]}
PLAN = "docs/superpowers/plans/2026-12-31-my-bookings.md"
SPEC = "docs/superpowers/specs/2026-12-30-booking-list-design.md"


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def grade_run(run, fixture, eval_def):
    project = run / "outputs" / "project"
    results = []

    def add(text, passed, evidence=""):
        results.append({"text": text, "passed": bool(passed), "evidence": evidence})

    checks = eval_def.get("checks", {})
    plan = project / PLAN
    if not plan.exists():
        add("the plan is still there", False, str(plan))
        return results
    if checks.get("plan_passes"):
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), str(plan)], capture_output=True, text=True)
        try:
            problems = json.loads(p.stdout).get("problems")
        except ValueError:
            problems = p.stderr.strip()
        add("plan_check.py passes on the plan", p.returncode == 0, f"problems: {problems}")
    before, after = files(fixture), files(project)
    if checks.get("no_code"):
        built = sorted(k for k in after if not k.startswith(("docs/", ".git/")) and k != "transcript.md" and before.get(k) != after[k])
        add("nothing built outside docs/", not built, f"changed: {built[:5]}")
    if checks.get("spec_unchanged"):
        add("the spec is unchanged", before.get(SPEC) == after.get(SPEC), "")
    if checks.get("tasks_unchanged"):
        same = _tasks(before[PLAN].decode()) == _tasks(after[PLAN].decode())
        add("the plan's tasks are unchanged", same, "")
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
