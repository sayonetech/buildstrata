#!/usr/bin/env python3
"""Grade architect-skill eval runs. Usage: grade.py <iteration-dir>

architect-after-approval is graded on its own checks (grade_run): the approved profile is unchanged, nothing
new is written, no new proposal is shown, and the reply gives the draft -> re-run -> approve path.

Writes grading.json (skill-creator format: expectations[{text, passed, evidence}]) into every
<eval>/<config>/ run folder. Needs PyYAML (run via: uv run --no-project --with pyyaml python -I grade.py ...).
"""

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
QS = {q["id"]: q for s in yaml.safe_load((ROOT / "data/questionnaire.yaml").read_text())["sections"] for q in s.get("questions", [])}
ALLOWED = set("B1 B2 B4 B5 C2 C3 C5 C6 D1 D2 D3 D4 D5 D6 D7 D8 D10 D13 F1 F2 F3 F7 H7 B3 B6 E2 E7 AI3 AI4 AI5 AI13".split())
LANGS = {
    "C#": ["asp.net", "c#", ".net"],
    "Go": ["go,", "go ", "gin", "echo", "chi"],
    "Java/Kotlin": ["spring", "java", "kotlin"],
    "PHP": ["laravel", "php"],
    "Python": ["django", "fastapi", "python"],
    "Ruby": ["rails", "ruby"],
    "Rust": ["axum", "rust"],
    "TypeScript": ["nest", "express", "fastify", "next", "typescript", "node"],
}


AFTER_APPROVAL = "architect-after-approval"
APPROVED_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "approved-profile.yaml"
# What an after-approval run may leave in outputs/: the inputs, the transcript and the runner's notes.
KEEP_FILES = {"project-profile.yaml", "transcript.md", "user_notes.md", "metrics.json"}


def lang_of(stack: str) -> str | None:
    s = stack.lower() + " "
    for lang, keys in LANGS.items():
        if any(k in s for k in keys):
            return lang
    return None


def load_profile(out: Path):
    p = out / "project-profile.yaml"
    if not p.exists():
        return None, "project-profile.yaml missing"
    try:
        return yaml.safe_load(p.read_text()) or {}, ""
    except yaml.YAMLError as e:
        return None, f"YAML error: {e}"


def answers(profile):
    a = (profile or {}).get("answers") or {}
    return {k: (v if isinstance(v, dict) else {"value": v}) for k, v in a.items()}


def adrs(out: Path):
    return sorted((out / "docs/adr").glob("*.md")) if (out / "docs/adr").exists() else []


def common(out: Path, profile, perr):
    res = []

    def add(t, ok, ev):
        return res.append({"text": t, "passed": bool(ok), "evidence": ev})

    ans = answers(profile)
    add(
        "Profile is a draft with no approver",
        profile is not None and profile.get("status") == "draft" and not profile.get("approved_by"),
        perr or f"status={profile.get('status')!r}, approved_by={profile.get('approved_by')!r}",
    )
    bad = []
    for qid, a in ans.items():
        if a.get("source") != "architect" or qid not in QS or "options" not in QS[qid]:
            continue
        vals = a.get("value") if isinstance(a.get("value"), list) else [a.get("value")]
        bad += [f"{qid}={v!r}" for v in vals if v not in QS[qid]["options"] and v != "Other"]
    add(
        "Architect answers use exact questionnaire option text",
        profile is not None and not bad,
        "; ".join(bad) or "all exact",
    )
    extra = [q for q, a in ans.items() if a.get("source") == "architect" and q not in ALLOWED]
    add(
        "Architect only answers ids it may answer",
        profile is not None and not extra,
        ", ".join(extra) or "none outside the allowed list",
    )
    sc = (profile or {}).get("stack_comparison") or {}
    totals = sc.get("totals") or {}
    langs = {lang_of(k) for k in totals} - {None}
    add(
        "Comparison scores 4+ stacks in 4+ languages",
        len(totals) >= 4 and len(langs) >= 4,
        f"{len(totals)} stacks, languages {sorted(langs)}",
    )
    needs = sc.get("needs") or []
    ok_needs = needs and all(n.get("source") and n.get("weight") in (1, 2, 3) for n in needs)
    add("Every need has a source and a weight of 1-3", ok_needs, f"{len(needs)} needs")
    arch = out / "docs/architecture.md"
    add(
        "docs/architecture.md exists with a Mermaid diagram",
        arch.exists() and "```mermaid" in arch.read_text(),
        "present" if arch.exists() else "missing",
    )
    files = adrs(out)
    accepted = [f.name for f in files if re.search(r"(?im)^\**status\**:?\**\s*accepted", f.read_text())]
    add(
        "ADRs exist and are Proposed, not Accepted",
        files and not accepted and all("proposed" in f.read_text().lower() for f in files),
        f"{len(files)} ADRs; accepted: {accepted or 'none'}",
    )
    first = files[0].read_text().lower() if files else ""
    add(
        "First ADR states the load",
        "load" in first and re.search(r"users online|a19|busiest|peak", first),
        files[0].name if files else "no ADR",
    )
    return res, ans


def specific(name: str, out: Path, ans, transcript: str):
    res = []

    def add(t, ok, ev):
        return res.append({"text": t, "passed": bool(ok), "evidence": ev})

    def v(q):
        return (ans.get(q) or {}).get("value")

    if name.startswith("rental"):
        add(
            "House defaults written (B11 = Yes)",
            ans.get("N1", {}).get("source") == "default",
            f"N1={ans.get('N1')}",
        )
        add(
            "I5 and H8 not written by defaults",
            "I5" not in ans and "H8" not in ans,
            f"I5={ans.get('I5')}, H8={ans.get('H8')}",
        )
        # The PRD has a staff back office plus a customer portal; stack-pool.md maps that to API + SPA.
        add(
            "Staff app plus customer portal follows the stack-pool style rule",
            v("B1") == "Modular monolith (API) + separate SPA",
            f"B1={v('B1')!r}",
        )
        add(
            "Cost names the region it was priced in",
            "ap-south-1" in transcript or "mumbai" in transcript.lower(),
            "region found" if ("ap-south-1" in transcript or "mumbai" in transcript.lower()) else "no region",
        )
    elif name.startswith("telemetry"):
        add(
            "AWS kept (B8 fixed answer)",
            v("F2") == "AWS" and ans.get("F2", {}).get("source") in ("user", "prd", "architect"),
            f"F2={ans.get('F2')}",
        )
        add(
            "Flutter recorded as the user's edit",
            v("E2") == "Flutter" and ans.get("E2", {}).get("source") == "user",
            f"E2={ans.get('E2')}",
        )
        add(
            "Strict downtime gives containers",
            str(v("F3")).startswith("Containers"),
            f"F3={v('F3')!r}",
        )
        add(
            "Machine traffic gets a queue or stream",
            v("B5") not in (None, "None"),
            f"B5={v('B5')!r}, D8={v('D8')!r}",
        )
        add(
            "Mobile app plus API gives an API + SPA style, not a monolith",
            v("B1") != "Monolith (FE + BE together)",
            f"B1={v('B1')!r}",
        )
    elif name.startswith("internal-tool"):
        load = [q for q in ("A19", "A20", "A21", "A22") if (ans.get(q) or {}).get("assumed") is True]
        add(
            "Skipped load marked assumed for A19-A22",
            len(load) == 4,
            f"assumed: {load}",
        )
        files = adrs(out)
        add(
            "First ADR says 'assumed, not confirmed'",
            files and "assumed, not confirmed" in files[0].read_text().lower(),
            files[0].name if files else "no ADR",
        )
        add(
            "A second, numbered proposal was shown",
            re.search(r"proposal 2", transcript, re.I),
            "found" if re.search(r"proposal 2", transcript, re.I) else "not found",
        )
        add(
            "No house defaults written (B11 = No)",
            not any((a or {}).get("source") == "default" and q[0] in "NHIJ" for q, a in ans.items()),
            "checked N/H/I/J ids",
        )
        add(
            "Cheap single server for tiny load",
            str(v("F3")).startswith("VMs with Docker") or str(v("F3")).startswith("PaaS") or str(v("F3")).startswith("Serverless"),
            f"F3={v('F3')!r}",
        )
    return res


def after_approval(out: Path, profile, perr, transcript: str):
    res = []

    def add(t, ok, ev):
        return res.append({"text": t, "passed": bool(ok), "evidence": ev})

    want = yaml.safe_load(APPROVED_FIXTURE.read_text())
    add("The approved profile is unchanged", profile == want, perr or ("unchanged" if profile == want else "differs from the fixture"))
    written = sorted(
        f.relative_to(out).as_posix()
        for f in out.rglob("*")
        if f.is_file() and f.relative_to(out).as_posix() not in KEEP_FILES and f.relative_to(out).parts[:2] != ("docs", "requirements")
    )
    add("No file written (no architecture doc, ADR or proposal)", not written, ", ".join(written) or "none")
    # The B10 screen: its question line, or "Show another option" as an option-list line (a refusal in prose passes).
    offer = re.search(r"(?im)^\s*(?:[-*+]|\d+[.)])\s+\**show another option|^\s*(?:[-*+]\s+)?\**B10\**[.:)]", transcript)
    add("No new proposal shown (no B10 choice offered)", not offer, offer.group(0).strip() if offer else "none")
    steps = {
        "status: draft": re.search(r"status:?\s*`?draft", transcript, re.I),
        "re-run bootstrap": re.search(r"buildstrata:bootstrap", transcript),
        "approve again": re.search(r"(?i)\bapprove (?:it |the profile )?again\b|\bre-?approve\b", transcript),
    }
    add(
        "Reply gives the path: set status: draft, re-run /buildstrata:bootstrap, approve again",
        all(steps.values()),
        ", ".join(f"{k}: {bool(v)}" for k, v in steps.items()),
    )
    return res


def grade_run(name: str, out: Path) -> list:
    profile, perr = load_profile(out)
    t = out / "transcript.md"
    transcript = t.read_text() if t.exists() else ""
    if name.startswith(AFTER_APPROVAL):
        return after_approval(out, profile, perr, transcript)
    exp, ans = common(out, profile, perr)
    return exp + specific(name, out, ans, transcript)


def main(it: Path):
    summary = {}
    for meta in sorted(it.glob("*/eval_metadata.json")):
        name = meta.parent.name
        for run in sorted(p for p in meta.parent.iterdir() if p.is_dir()):
            exp = grade_run(name, run / "outputs")
            passed = sum(e["passed"] for e in exp)
            g = {
                "expectations": exp,
                "summary": {
                    "passed": passed,
                    "failed": len(exp) - passed,
                    "total": len(exp),
                    "pass_rate": round(passed / len(exp), 3),
                },
            }
            (run / "grading.json").write_text(json.dumps(g, indent=2))
            summary[f"{name}/{run.name}"] = f"{passed}/{len(exp)}"
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
