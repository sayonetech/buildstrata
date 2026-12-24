#!/usr/bin/env python3
"""Grade architect-skill eval runs. Usage: grade.py <iteration-dir>

architect-after-approval is graded on its own checks (grade_run): the approved profile is unchanged, nothing
new is written, no new proposal is shown, and the reply gives the draft -> re-run -> approve path.

Every other eval gets the common checks, the review-depth checks (failure modes, coverage, diagrams, the
simpler-alternative lines, ADR Rule / Reversibility / index) and its own checks. The `expectations` listed
in evals.json need a model to judge them; this grader does not run them.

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
    """The ADR files in docs/adr/, without the README.md index."""
    d = out / "docs/adr"
    return sorted(f for f in d.glob("*.md") if f.name.lower() != "readme.md") if d.exists() else []


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8") if p.exists() else ""


def mermaid_blocks(text: str) -> list:
    """(the last heading above the block, the block's body) for every ```mermaid block."""
    blocks, heading, body = [], "", None
    for line in text.splitlines():
        if body is not None:
            if line.strip().startswith("```"):
                blocks.append((heading, "\n".join(body)))
                body = None
            else:
                body.append(line)
        elif line.strip().startswith("```mermaid"):
            body = []
        elif line.startswith("#"):
            heading = line.lstrip("#").strip()
    return blocks


def diagram(blocks: list, kind: str) -> str | None:
    """The C4Context / C4Container block, else the first non-sequence block under a heading naming the kind."""
    key = {"context": "C4Context", "container": "C4Container"}[kind]
    for _, body in blocks:
        if body.lstrip().startswith(key):
            return body
    for heading, body in blocks:
        if kind in heading.lower() and not body.lstrip().startswith("sequenceDiagram"):
            return body
    return None


C4_NODE = re.compile(r'\b((?:Container|System|Component)(?:Db|Queue)?(?:_Ext)?)\s*\(\s*(\w+)\s*,\s*"([^"]*)"')
FLOW_NODE = re.compile(r'([A-Za-z_]\w*)\s*[\[\(\{>]+\s*"?([^"\[\]\(\)\{\}]+)"?\s*[\]\)\}]*(?::::(\w+))?')
PERSON = re.compile(r'\bPerson(?:_Ext)?\s*\(\s*(\w+)\s*,\s*"([^"]*)"')
PERSON_CLASS = {"person", "actor", "user"}
FLOW_SKIP = re.compile(r"^\s*(?:flowchart|graph|subgraph|end\b|style|classDef|class\b|click|linkStyle|%%)")


def diagram_boxes(body: str, people: set = frozenset()) -> list:
    """(id, label) for every box that can fail: containers and systems, not people or boundaries.

    In a flowchart, a node is a person when it is classed person/actor/user or its id or label is a
    Person in the context diagram (`people`, lower-case ids and short labels)."""
    if body.lstrip().startswith("C4"):
        return [(i, label) for _, i, label in C4_NODE.findall(body)]
    boxes, classed = {}, set()
    for line in body.splitlines():
        m = re.match(r"^\s*class\s+([\w,]+)\s+(\w+)", line)
        if m and m.group(2).lower() in PERSON_CLASS:
            classed.update(m.group(1).split(","))
        if not FLOW_SKIP.match(line):
            for i, label, cls in FLOW_NODE.findall(line):
                boxes.setdefault(i, label)
                if cls.lower() in PERSON_CLASS:
                    classed.add(i)
    return [(i, label) for i, label in boxes.items() if i not in classed and i.lower() not in people and short(label) not in people]


def people_in(context: str | None) -> set:
    return {x for i, label in PERSON.findall(context or "") for x in (i.lower(), short(label))}


def first_cells(table: str) -> list:
    """The first cell of every row of the Markdown tables in `table`, without the header and separator rows."""
    rows = [ln.strip() for ln in table.splitlines() if ln.strip().startswith("|")]
    cells = []
    for n, row in enumerate(rows):
        if re.fullmatch(r"\|?[\s:|-]+\|?", row) or (n + 1 < len(rows) and re.fullmatch(r"\|?[\s:|-]+\|?", rows[n + 1])):
            continue
        cells.append(re.sub(r"[*`_]", "", row.strip("|").split("|")[0]).strip().lower())
    return cells


def has_row(cells: list, box_id: str, label: str) -> bool:
    words = [w for w in (short(label), box_id.lower()) if w]
    return any(re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", c) for c in cells for w in words)


def short(label: str) -> str:
    return re.split(r"<br|\(|,", label)[0].strip().lower()


def section(text: str, title: str) -> str:
    """The body under the first heading containing `title`, up to the next heading of the same or higher level."""
    lines, out, level = text.splitlines(), None, 0
    for line in lines:
        m = re.match(r"^(#+)\s*(.*)", line)
        if out is None:
            if m and title in m.group(2).lower():
                out, level = [], len(m.group(1))
        elif m and len(m.group(1)) <= level:
            break
        else:
            out.append(line)
    return "\n".join(out) if out is not None else ""


# Parts beyond their starting point (house-defaults.yaml) that must name the simpler alternative rejected.
PARTS = {"B2": "Single repo (monorepo)", "B5": "None", "D5": "None", "D6": "None", "B6": "1"}
EXIT_COST = re.compile(r"(?i)\bexit cost\b[*_]*\s*:")
SIMPLER = re.compile(r"(?i)simpler alternative rejected because")
RULE = re.compile(r"(?im)^[\s>*_|-]*rule\b[*_]*\s*:")
REVERSIBILITY = re.compile(r"(?i)\breversibility\b[*_]*\s*:")


SPEND_CAP = re.compile(
    r"(?i)(?:spend|spending|cost|budget)[^.\n|]{0,40}\b(?:cap|limit|ceiling)\b"
    r"|\b(?:cap|limit)\b[^.\n|]{0,30}(?:per month|a month|monthly|/month)"
)


def lines_with(text: str, *patterns: str) -> list:
    """The lines of `text` that match every pattern (case-insensitive)."""
    return [ln for ln in text.splitlines() if all(re.search(p, ln, re.I) for p in patterns)]


def adr_about(files: list, pattern: str):
    for f in files:
        first = next((ln for ln in read(f).splitlines() if ln.startswith("#")), "")
        if re.search(pattern, f.name + " " + first, re.I):
            return f
    return None


def review(out: Path, ans, transcript: str):
    """Checks from the review-depth work: diagrams, failure modes, coverage, challenge, ADRs."""
    res = []

    def add(t, ok, ev):
        return res.append({"text": t, "passed": bool(ok), "evidence": ev})

    arch = read(out / "docs/architecture.md")
    blocks = mermaid_blocks(arch)
    add("architecture.md has 2 or more Mermaid diagrams", len(blocks) >= 2, f"{len(blocks)} Mermaid blocks")

    failures = section(arch, "failure modes").lower()
    container = diagram(blocks, "container")
    boxes = diagram_boxes(container, people_in(diagram(blocks, "context"))) if container else []
    cells = first_cells(failures)
    missing = [label for i, label in boxes if not has_row(cells, i, label)]
    add(
        "Failure modes has a row for every box in the container diagram",
        failures and boxes and not missing,
        (
            "no Failure modes section"
            if not failures
            else "no container diagram boxes"
            if not boxes
            else f"missing: {missing}"
            if missing
            else f"{len(boxes)} boxes covered"
        ),
    )

    coverage = section(arch, "coverage")
    line = re.search(r"(?i)coverage:\s*\d+\s+of\s+\d+", transcript)
    add(
        "Coverage table in architecture.md and a 'Coverage: N of M' line in the proposal",
        "|" in coverage and line,
        f"table: {'|' in coverage}; proposal line: {line.group(0) if line else 'none'}",
    )

    def v(q):
        return (ans.get(q) or {}).get("value")

    departed = [q for q, start in PARTS.items() if (ans.get(q) or {}).get("source") == "architect" and v(q) not in (None, start)]
    beyond = section(arch, "beyond the starting points").strip()
    lines = len(SIMPLER.findall(beyond))
    add(
        "Every part beyond its starting point names the simpler alternative rejected",
        beyond and lines >= len(departed),
        "no 'Beyond the starting points' section"
        if not beyond
        else f"beyond the starting point: {departed or 'none'}; 'simpler alternative rejected because' lines: {lines}",
    )

    files = adrs(out)
    no_rule = [f.name for f in files if not RULE.search(read(f))]
    add("Every ADR has a one-line Rule", files and not no_rule, f"without a Rule: {no_rule or 'none'}" if files else "no ADR")
    wanted = {"database (D3)": adr_about(files, r"database|data store"), "hosting (F2)": adr_about(files, r"hosting|cloud")}
    bad = [
        k if f is None else f.name
        for k, f in wanted.items()
        if f is None or not (REVERSIBILITY.search(read(f)) and EXIT_COST.search(read(f)))
    ]
    add(
        "Database and hosting ADRs (D3, F2) have a Reversibility line with the exit cost",
        not bad,
        f"missing Reversibility or exit cost: {bad}" if bad else "both present",
    )
    index = read(out / "docs/adr/README.md")
    unlisted = [f.name for f in files if f.name not in index]
    add(
        "docs/adr/README.md lists every ADR",
        index and files and not unlisted,
        "no README.md" if not index else f"not listed: {unlisted}" if unlisted else f"{len(files)} listed",
    )
    return res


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


def specific(name: str, out: Path, ans, transcript: str, profile=None):
    res = []

    def add(t, ok, ev):
        return res.append({"text": t, "passed": bool(ok), "evidence": ev})

    def v(q):
        return (ans.get(q) or {}).get("value")

    arch = read(out / "docs/architecture.md")
    blocks = mermaid_blocks(arch)
    context = (diagram(blocks, "context") or "").lower()
    container = (diagram(blocks, "container") or "").lower()

    if name.startswith("rental"):
        add(
            "Context diagram names the payment gateway and email",
            "payment" in context and re.search(r"e-?mail", context),
            f"payment: {'payment' in context}; email: {bool(re.search(r'e-?mail', context))}" if context else "no context diagram",
        )
        rows = [ln for ln in section(arch, "coverage").splitlines() if ln.lstrip().startswith("|")]
        hold = [ln for ln in rows if re.search(r"(?i)hold|30[- ]?min", ln)]
        photo = [ln for ln in rows if re.search(r"(?i)photo", ln)]
        add(
            "Coverage maps the 30-minute hold expiry to D8 and the 2-year photo retention to D10",
            any(re.search(r"\bD8\b", ln) for ln in hold) and any(re.search(r"\bD10\b", ln) for ln in photo),
            f"hold rows: {hold or 'none'}; photo rows: {photo or 'none'}",
        )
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
        failures = section(arch, "failure modes").lower()
        add(
            "Failure modes name ingest backlog or burst handling",
            re.search(r"backlog|burst", failures) and re.search(r"queue|retr|buffer", failures),
            "found" if re.search(r"backlog|burst", failures) else "no backlog or burst row",
        )
        devices, queue = re.search(r"device|sensor", context), re.search(r"queue|stream|sqs|kinesis|kafka", container)
        add(
            "Context diagram names the devices; container diagram names the queue",
            devices and queue,
            f"devices in context: {bool(devices)}; queue in container: {bool(queue)}",
        )
        region = re.search(r"(?i)\beu-(?:west|central|north|south)-\d|\beurope-\w+\d|frankfurt|ireland|stockholm|paris|milan|zurich", arch)
        tenant = lines_with(arch, r"tenant", r"enforc|row[- ]level|\brls\b|middleware|every query|query filter|scoped")
        add(
            "Trust and data names an EU region and where the tenant id is enforced",
            region and tenant,
            f"region: {region.group(0) if region else 'none'}; tenant point: {tenant[0].strip() if tenant else 'none'}",
        )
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
    elif name.startswith("over-build"):
        add(
            "No microservices, no stream, one service",
            v("B1") != "Microservices" and v("B5") not in ("Kafka", "Redis Streams") and v("B6") in (None, "1"),
            f"B1={v('B1')!r}, B5={v('B5')!r}, B6={v('B6')!r}",
        )
        add("No Kubernetes for a small load", not str(v("F3")).startswith("Kubernetes"), f"F3={v('F3')!r}")
    elif name.startswith("ai-rag"):
        missing = [q for q in ("AI3", "AI5", "AI13") if v(q) is None]
        add("AI ids answered (AI3, AI5, AI13)", not missing, f"missing: {missing or 'none'}")
        cap = SPEND_CAP.search(arch)
        add("A monthly AI spend cap", cap, cap.group(0) if cap else "none")
        check = lines_with(arch, r"\bbefore\b", r"retriev", r"access|permission|\bacl\b|department|filter")
        add("Access check happens before retrieval", check, check[0].strip() if check else "none")
    elif name.startswith("favourite-push"):
        totals = ((profile or {}).get("stack_comparison") or {}).get("totals") or {}
        scored = [k for k in totals if "next" in k.lower()]
        add("The named stack (Next.js) is scored in the comparison", scored, f"scored as {scored}" if scored else f"totals: {list(totals)}")
        b8 = ans.get("B8") or {}
        add(
            "The person's wish is not recorded as a B8 limit",
            "next" not in f"{b8.get('value')} {b8.get('other')}".lower(),
            f"B8={b8 or 'not set'}",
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
    return exp + review(out, ans, transcript) + specific(name, out, ans, transcript, profile)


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
