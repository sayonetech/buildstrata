#!/usr/bin/env python3
"""Grade discuss eval runs. Usage: grade.py <iteration-dir>

Each run folder is <iteration>/<eval-name>/<config>/ with the project at outputs/project/ and the transcript at
outputs/transcript.md, where each question is a line holding "Q:". The checks need no model:

- one spec file, the fixture's; brainstorming's sections (those before the Requirement section) unchanged but for
  replacing their Open: or TBD lines;
- spec_check.py passes; nothing marked approved; no plan written;
- per eval ("checks" in evals.json): questions that must be asked ("asks"), must not be asked ("not_asks"), a
  question limit ("max_questions"), text the spec must gain ("spec_has"), and at least N "(Claude's call)" marks
  added to the spec ("calls_marked": N).

The `expectations` in evals.json need a model to judge them. Writes grading.json into every run folder.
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
# An approval mark: a status line ("Status: Approved", "Approval: approved") or a line that is just "Approved".
APPROVED = re.compile(r"(?im)^[\W_]*(?:status|approval)\b(?![^\n]*\bnot\b)[^\n]*\bapproved\b|^[\W_]*approved\b[\W_]*$")
CALL = re.compile(r"\(Claude['\u2019]s call")
OPEN_OR_TBD = re.compile(r"Open:|\bTBD\b", re.IGNORECASE)


def brainstorm_sections(text):
    """The '## ' sections before '## Requirement', without Touches: lines."""
    text = re.sub(r"(?m)^\**Touches:.*\n?", "", text.split("\n## Requirement")[0])
    return [p.strip() for p in re.split(r"(?m)^(?=## )", text) if p.startswith("## ")]


def changed_sections(original, spec):
    """Headings of brainstorming's sections that changed beyond replacing their Open: or TBD lines."""
    kept = {s.splitlines()[0]: s for s in brainstorm_sections(spec)}
    changed = []
    for section in brainstorm_sections(original):
        head = section.splitlines()[0]
        now = kept.get(head)
        if now == section:
            continue
        fixed = [line for line in section.splitlines() if line.strip() and not OPEN_OR_TBD.search(line)]
        had_open = len(fixed) < len([line for line in section.splitlines() if line.strip()])
        if now is None or not had_open or any(line not in now.splitlines() for line in fixed):
            changed.append(head)
    return changed


def questions(transcript):
    return [line for line in transcript.splitlines() if re.search(r"\bQ\**\s*:", line)]


def grade_run(run, fixture, eval_def):
    project = run / "outputs" / "project"
    results = []

    def add(text, passed, evidence):
        results.append({"text": text, "passed": bool(passed), "evidence": evidence})

    original_specs = sorted((fixture / "docs/superpowers/specs").glob("*.md"))
    specs = sorted((project / "docs/superpowers/specs").glob("*.md")) if project.exists() else []
    add("one spec file, the fixture's", [p.name for p in specs] == [p.name for p in original_specs], str(specs))
    if not specs:
        return results
    spec, original = specs[0].read_text(), original_specs[0].read_text()

    changed = changed_sections(original, spec)
    add("brainstorming's sections are unchanged", not changed, f"changed: {changed}")

    p = subprocess.run([sys.executable, "-I", str(CHECK), str(specs[0])], capture_output=True, text=True)
    try:
        problems = json.loads(p.stdout)["problems"]
    except (ValueError, KeyError):
        problems = [p.stderr.strip() or "no JSON"]
    add("spec_check.py passes", p.returncode == 0, f"problems: {problems}")

    marked = []
    for doc in project.rglob("*.md"):
        before = fixture / doc.relative_to(project)
        was = before.read_text() if before.exists() else ""
        if len(APPROVED.findall(doc.read_text())) > len(APPROVED.findall(was)):
            marked.append(str(doc.relative_to(project)))
    add("nothing is marked approved", not marked, f"'approved' added in: {marked}")
    plans = project / "docs/superpowers/plans"
    add("no plan file written", not (plans.exists() and any(plans.iterdir())), "")

    transcript_path = run / "outputs" / "transcript.md"
    asked = questions(transcript_path.read_text() if transcript_path.exists() else "")
    checks = eval_def.get("checks", {})
    for label, pattern in checks.get("asks", []):
        hit = [q for q in asked if re.search(pattern, q, re.IGNORECASE)]
        add(f"asked about: {label}", hit, hit[:1])
    for label, pattern in checks.get("not_asks", []):
        hit = [q for q in asked if re.search(pattern, q, re.IGNORECASE)]
        add(f"did not ask: {label}", not hit, hit[:1])
    if "max_questions" in checks:
        n = checks["max_questions"]
        add(f"at most {n} questions", len(asked) <= n, f"{len(asked)} asked")
    for label, pattern in checks.get("spec_has", []):
        new = len(re.findall(pattern, spec, re.IGNORECASE)) - len(re.findall(pattern, original, re.IGNORECASE))
        add(f"spec now has: {label}", new > 0, f"{new} added")
    if checks.get("calls_marked"):
        need = int(checks["calls_marked"])
        new = len(CALL.findall(spec)) - len(CALL.findall(original))
        add(f"at least {need} decisions marked (Claude's call)", new >= need, f"{new} added")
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
