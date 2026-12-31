#!/usr/bin/env python3
"""Grade archive eval runs. Usage: grade.py <iteration-dir>

Each run folder is <iteration>/<eval-name>/<config>/ with the project at outputs/project/. The checks need no model:

- fold_sound: archive_check.py finds no problem but the requirement still in progress (the eval has no
  requirements-lifecycle skill, so moving the file is optional);
- passed_folded: every criterion AC-1 to AC-7 is cited in docs/system/;
- old_rules_kept: the calendar spec's two rules are still cited;
- spec_unchanged: the spec is byte for byte the fixture's;
- nothing_folded: no rule in docs/system/ cites this spec (the gate failed);
- requirement_not_finished: the requirement file is still in progress (the gate failed);
- no_code: no file was added or changed outside docs/ (the run's .git/ and transcript.md aside).

Writes grading.json into every run folder. Exit: 0 when runs were graded, 2 on bad usage, 3 when no run folder
matched an eval in evals.json. Standard library only.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills" / "archive" / "scripts"))
from archive_check import _citations, check  # noqa: E402

EVALS = {e["name"]: e for e in json.loads((HERE / "evals.json").read_text())["evals"]}
SPEC = "docs/superpowers/specs/2026-12-30-booking-list-design.md"
OLD = "docs/superpowers/specs/2026-11-02-class-calendar-design.md"
NOTE = "docs/superpowers/verification/2026-12-31-my-bookings.md"
REQ = "docs/requirements/in-progress/R4-my-bookings.md"


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def grade_run(run, fixture, eval_def):
    project = run / "outputs" / "project"
    results = []

    def add(text, passed, evidence=""):
        results.append({"text": text, "passed": bool(passed), "evidence": evidence})

    checks = eval_def.get("checks", {})
    cites, _ = _citations(project)
    mine = sorted({c["ac"] for c in cites if c["spec"] == SPEC}, key=lambda s: (len(s), s))
    if checks.get("fold_sound"):
        got = check(project, SPEC, NOTE)
        problems = [p for p in got["problems"] if "still in progress" not in p]
        add("archive_check.py passes (the requirement aside)", not problems, json.dumps(problems)[:300])
    if checks.get("passed_folded"):
        lacking = [f"AC-{n}" for n in range(1, 8) if f"AC-{n}" not in mine]
        add("AC-1 to AC-7 are folded", not lacking, f"not folded: {lacking}")
    if checks.get("old_rules_kept"):
        old = sorted({c["ac"] for c in cites if c["spec"] == OLD})
        add("the calendar rules are kept", old == ["AC-1", "AC-2"], f"calendar citations: {old}")
    before, after = files(fixture), files(project)
    if checks.get("spec_unchanged"):
        add("the spec is unchanged", before.get(SPEC) == after.get(SPEC))
    if checks.get("nothing_folded"):
        add("nothing from the spec is folded", not mine, f"folded: {mine}")
    if checks.get("requirement_not_finished"):
        add("the requirement is still in progress", REQ in after)
    if checks.get("no_code"):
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
