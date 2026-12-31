#!/usr/bin/env python3
"""Grade api-contract eval runs. Usage: grade.py <iteration-dir>

Each run folder is <iteration>/<eval-name>/<config>/ with the project at outputs/project/. The checks need no model:

- contract_sound: contract_check.py owner passes on the spec, openapi.yaml and CHANGELOG-api.md;
- path_added: openapi.yaml has the cancel endpoint;
- version: info.version is the eval's expected version;
- breaking_handled: `start` is still in the contract for /v1 callers (D15: a break goes in a new version);
- changelog_entry: the changelog has an entry for info.version, and the version moved;
- no_code: no file was added or changed outside openapi.yaml, CHANGELOG-api.md, docs/ and contracts/ (the run's
  .git/ and transcript.md aside).

Writes grading.json into every run folder. Exit: 0 when runs were graded, 2 on bad usage, 3 when no run folder
matched an eval in evals.json. Standard library only.
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills" / "api-contract" / "scripts"))
from contract_check import changelog_has, check_owner, info_version  # noqa: E402

EVALS = {e["name"]: e for e in json.loads((HERE / "evals.json").read_text())["evals"]}
SPEC = "docs/superpowers/specs/2026-12-31-cancel-booking-design.md"
ALLOWED = ("openapi.yaml", "CHANGELOG-api.md", "transcript.md")


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def read(project, rel):
    p = project / rel
    return p.read_text(encoding="utf-8-sig") if p.is_file() else ""


def grade_run(run, fixture, eval_def):
    project = run / "outputs" / "project"
    results = []

    def add(text, passed, evidence=""):
        results.append({"text": text, "passed": bool(passed), "evidence": evidence})

    checks = eval_def.get("checks", {})
    spec, contract, log = read(project, SPEC), read(project, "openapi.yaml"), read(project, "CHANGELOG-api.md")
    version = info_version(contract)
    if checks.get("contract_sound"):
        got = check_owner(spec, contract, log)
        add("contract_check.py owner passes", got["ok"], json.dumps(got["problems"])[:300])
    if checks.get("path_added"):
        block = re.search(r"^  /v1/bookings/\{id\}/cancel:\s*\n((?:    .*\n|\s*\n)*)", contract + "\n", re.M)
        has_post = bool(block and re.search(r"^    post:", block.group(1), re.M))
        add("openapi.yaml has POST /v1/bookings/{id}/cancel", has_post)
    if checks.get("version"):
        add(f"info.version is {checks['version']}", version == checks["version"], str(version))
    if checks.get("breaking_handled"):
        kept = re.search(r"^\s+start:\s*$", contract, re.M) is not None
        label = "the rename keeps `start` for /v1 callers (D15: breaks go in a new version)"
        add(label, kept, f"version {version}, start kept: {kept}")
    if checks.get("changelog_entry"):
        moved = version and version != info_version(read(fixture, "openapi.yaml"))
        add("the changelog has an entry for the new version", moved and changelog_has(log, version), str(version))
    if checks.get("no_code"):
        before, after = files(fixture), files(project)
        changed = [
            p
            for p in sorted(set(before) | set(after))
            if before.get(p) != after.get(p) and p not in ALLOWED and not p.startswith(("docs/", "contracts/", ".git/"))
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
