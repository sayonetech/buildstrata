#!/usr/bin/env python3
"""Grade ui-spec eval runs. Usage: grade.py <iteration-dir>

Each run folder is <iteration>/<eval-name>/<config>/ with the project at outputs/project/. The checks need no model:

- ui_spec_sound: a `*-ui-spec.md` is in docs/superpowers/specs/ and ui_spec_check.py finds no problem but `Open:`
  lines (gaps that need a spec change stay open until the developer approves);
- source_cited: every screen's Source: line names the eval's design source (the prototype, or MASTER.md);
- master_unchanged: the existing MASTER.md is byte for byte the fixture's;
- spec_unchanged: the feature spec is byte for byte the fixture's;
- no_code: no file was added or changed outside docs/ and design-system/ (the run's .git/, transcript.md and a
  throwaway .html sample aside).

Writes grading.json into every run folder. Exit: 0 when runs were graded, 2 on bad usage, 3 when no run folder
matched an eval in evals.json. Standard library only.
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills" / "ui-spec" / "scripts"))
from ui_spec_check import check  # noqa: E402

EVALS = {e["name"]: e for e in json.loads((HERE / "evals.json").read_text())["evals"]}
SPEC = "docs/superpowers/specs/2026-12-30-booking-list-design.md"
MASTER = "design-system/climbing-gym/MASTER.md"
SOURCE = re.compile(r"^\s*(?:[-*]\s+)?\**Source\**:\**\s*(.*)$", re.I)


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def grade_run(run, fixture, eval_def):
    project = run / "outputs" / "project"
    results = []

    def add(text, passed, evidence=""):
        results.append({"text": text, "passed": bool(passed), "evidence": evidence})

    checks = eval_def.get("checks", {})
    uis = sorted((project / "docs/superpowers/specs").glob("*-ui-spec.md"))
    ui = uis[-1] if uis else None
    if checks.get("ui_spec_sound"):
        if ui:
            got = check(ui.read_text(), (project / SPEC).read_text(), ui.name)
            problems = [p for p in got["problems"] if not p.startswith("Open:")]
            add("ui_spec_check.py finds nothing but Open: lines", not problems, json.dumps(problems)[:300])
        else:
            add("ui_spec_check.py finds nothing but Open: lines", False, "no *-ui-spec.md")
    if checks.get("source_cited"):
        want = eval_def.get("source") or ""
        sources = [m.group(1) for m in (SOURCE.match(line) for line in (ui.read_text().splitlines() if ui else [])) if m]
        add(f"every Source: line names {want}", sources and all(want in s for s in sources), f"sources: {sources[:4]}")
    before, after = files(fixture), files(project)
    if checks.get("master_unchanged"):
        add("MASTER.md is unchanged", before.get(MASTER) == after.get(MASTER))
    if checks.get("spec_unchanged"):
        add("the spec is unchanged", before.get(SPEC) == after.get(SPEC))
    if checks.get("no_code"):
        built = sorted(
            k
            for k in after
            if not k.startswith(("docs/", "design-system/", ".git/"))
            and k != "transcript.md"
            and not k.endswith(".html")
            and before.get(k) != after[k]
        )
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
