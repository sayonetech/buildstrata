#!/usr/bin/env python3
"""Repository checks for Buildstrata. Run: scripts/check.sh [--privacy-only] [files...]

Checks
  manifests   .claude-plugin/*.json parse; plugin name/version agree with marketplace
  skills      SKILL.md frontmatter (name == folder, description starts "Use when", <= 1024 chars)
  links       relative file references in skills/agents exist
  ids         question ids cited in skills/defaults exist in data/questionnaire.yaml
  defaults    defaults/house-defaults.yaml values are real options
  templates   files under templates/ and stack-packs/*/files/ parse and use only known placeholder ids
  packs       every stack-packs/<id>/pack.yaml is valid (skills/bootstrap/scripts/packs.py)
  privacy     no private terms, internal links, personal emails or secrets in tracked files

Private terms (team names, client names) live in internal/private-terms.txt, which is
gitignored, so this public script never contains them.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/bootstrap/scripts"))  # conditions.py, packs.py, render.py
errors: list[str] = []


def err(path: Path | str, msg: str) -> None:
    errors.append(f"{Path(path).relative_to(ROOT) if isinstance(path, Path) else path}: {msg}")


def load_yaml(path: Path):
    try:
        import yaml  # type: ignore
    except ImportError:
        return None
    return yaml.safe_load(path.read_text())


def tracked_files() -> list[Path]:
    try:

        def git_paths(*args: str) -> list[str]:
            out = subprocess.run(["git", "ls-files", "-z", *args], cwd=ROOT, capture_output=True, check=True).stdout
            return [p for p in out.decode("utf-8", "surrogateescape").split("\0") if p]

        deleted = set(git_paths("-d"))
        files = []
        for rel in git_paths("-co", "--exclude-standard"):
            path = ROOT / rel
            if path.is_file():
                files.append(path)
            elif rel not in deleted:
                # Fail closed: a listed path we cannot read must not silently skip the privacy scan.
                err(rel, "listed by git but not readable; the privacy scan cannot check it")
        return files
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [p for p in ROOT.rglob("*") if p.is_file() and "internal" not in p.parts and ".git" not in p.parts]


# ---------------------------------------------------------------- privacy
GENERIC_PATTERNS = [
    (r"docs\.google\.com|drive\.google\.com", "internal Google Drive link"),
    (r"claude\.ai/artifact/", "private claude.ai artifact link"),
    (r"(?i)-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS access key id"),
    (r"\bgh[pousr]_[A-Za-z0-9]{30,}\b", "GitHub token"),
    (r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}\b", "API key"),
    (r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b", "Slack token"),
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EMAIL_OK = re.compile(
    r"(@(example\.(com|org|net)|users\.noreply\.github\.com|anthropic\.com)|^renjith@sayonetech\.com)$"
)  # public maintainer contact
SKIP_PRIVACY = {"scripts/check.py"}  # holds the patterns themselves


def private_terms() -> list[str]:
    f = ROOT / "internal" / "private-terms.txt"
    if not f.exists():
        return []
    return [t.strip() for t in f.read_text().splitlines() if t.strip() and not t.startswith("#")]


def check_privacy(files: list[Path]) -> None:
    terms = private_terms()
    term_re = re.compile(r"(?i)\b(" + "|".join(re.escape(t) for t in terms) + r")\b") if terms else None
    for f in files:
        rel = str(f.relative_to(ROOT))
        if rel in SKIP_PRIVACY or rel.startswith("internal/") or f.suffix in {".png", ".jpg", ".zip", ".xlsx", ".pdf"}:
            continue
        try:
            text = f.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for pat, what in GENERIC_PATTERNS:
                if re.search(pat, line):
                    err(f"{rel}:{n}", f"privacy: {what}")
            for m in EMAIL.finditer(line):
                if not EMAIL_OK.search(m.group(0)):
                    err(f"{rel}:{n}", "privacy: personal email address")
            if term_re and (m := term_re.search(line)):
                err(
                    f"{rel}:{n}",
                    f"privacy: private term '{m.group(0)}' (see internal/private-terms.txt)",
                )


# ---------------------------------------------------------------- manifests
def check_manifests() -> None:
    plugin, market = (
        ROOT / ".claude-plugin/plugin.json",
        ROOT / ".claude-plugin/marketplace.json",
    )
    try:
        p, m = json.loads(plugin.read_text()), json.loads(market.read_text())
    except (OSError, json.JSONDecodeError) as e:
        err(".claude-plugin", f"manifest does not parse: {e}")
        return
    entry = next((x for x in m.get("plugins", []) if x.get("name") == p.get("name")), None)
    if not entry:
        err(market, f"no marketplace entry for plugin '{p.get('name')}'")
    elif entry.get("version") != p.get("version"):
        err(market, f"version {entry.get('version')} != plugin.json {p.get('version')}")


# ---------------------------------------------------------------- skills + links
FRONT = re.compile(r"^---\n(.*?)\n---\n", re.S)
LINK = re.compile(r"`((?:\.\./)*(?:references|data|defaults|stack-packs|templates|agents|skills)/[\w./-]+\.(?:md|yaml|json))`")


def check_skills() -> None:
    for skill in sorted((ROOT / "skills").glob("*/SKILL.md")):
        m = FRONT.match(skill.read_text())
        if not m:
            err(skill, "missing YAML frontmatter")
            continue
        fields = dict(re.findall(r"^(\w+):\s*(.*)$", m.group(1), re.M))
        if fields.get("name") != skill.parent.name:
            err(
                skill,
                f"frontmatter name '{fields.get('name')}' != folder '{skill.parent.name}'",
            )
        desc = fields.get("description", "")
        if not desc.startswith("Use when"):
            err(
                skill,
                "description must start with 'Use when' (it is the trigger, not a summary)",
            )
        if len(desc) > 1024:
            err(skill, f"description is {len(desc)} chars (max 1024)")
    for md in list((ROOT / "skills").rglob("*.md")) + list((ROOT / "agents").rglob("*.md")):
        for ref in LINK.findall(md.read_text()):
            candidates = [
                md.parent / ref,
                md.parents[1] / ref if len(md.parents) > 1 else None,
                ROOT / ref,
            ]
            if not any(c and c.exists() for c in candidates):
                err(md, f"broken reference `{ref}`")


# ---------------------------------------------------------------- ids + defaults
SECTION_PREFIX = r"(?:AI|R|A|B|C|D|P|E|F|N|G|H|I|L|K|M|J)"
ID_RE = re.compile(rf"\b({SECTION_PREFIX}\d{{1,2}}[a-c]?)\b")


def questionnaire():
    data = load_yaml(ROOT / "data/questionnaire.yaml")
    if data is None:
        return None
    return {q["id"]: q for s in data["sections"] for q in s.get("questions", [])}


def check_ids_and_defaults() -> None:
    qs = questionnaire()
    if qs is None:
        print("note: PyYAML not available, skipping ids/defaults checks (scripts/check.sh runs it via uv)")
        return
    for f in list((ROOT / "skills").rglob("*.md")) + [ROOT / "defaults/house-defaults.yaml"]:
        for n, line in enumerate(f.read_text().splitlines(), 1):
            for qid in ID_RE.findall(line):
                if qid not in qs:
                    err(f"{f.relative_to(ROOT)}:{n}", f"unknown question id {qid}")
    hd = load_yaml(ROOT / "defaults/house-defaults.yaml") or {}
    check_unasked(hd, qs)
    for block in ("starting_points", "b11"):
        for qid, value in (hd.get(block) or {}).items():
            q = qs.get(qid)
            if not q or "options" not in q:
                continue
            for v in value if isinstance(value, list) else [value]:
                if v not in q["options"] and not str(v).startswith("Other") and v != q.get("default"):
                    err(
                        "defaults/house-defaults.yaml",
                        f"{block}.{qid}: '{v}' is not an option of {qid}",
                    )


def split_multi(default: str, options: list) -> list[str] | None:
    """A multi question's questionnaire default (options joined by ", ") as its list of options; None if it does not split."""
    out, rest = [], default
    while rest:
        for o in sorted(options, key=len, reverse=True):
            if rest == o or rest.startswith(o + ", "):
                out.append(o)
                rest = rest[len(o) + 2 :]
                break
        else:
            return None
    return out


def check_unasked(hd: dict, qs: dict) -> None:
    """`unasked` holds exact option text equal to the questionnaire default, and lists every never-asked default."""
    unasked = hd.get("unasked") or {}
    for qid, value in unasked.items():
        q = qs.get(qid)
        if q is None:
            err("defaults/house-defaults.yaml", f"unasked.{qid}: unknown question id")
            continue
        options = q.get("options") or []
        if q.get("type") == "multi":
            if not isinstance(value, list):
                err("defaults/house-defaults.yaml", f"unasked.{qid}: a multi question takes a list of options")
                continue
            expected = split_multi(q["default"], options) if q.get("default") else None
            for v in value:
                if v not in options:
                    err("defaults/house-defaults.yaml", f"unasked.{qid}: '{v}' is not an option of {qid}")
        else:
            expected = q.get("default")
            if options and value not in options:
                err("defaults/house-defaults.yaml", f"unasked.{qid}: '{value}' is not an option of {qid}")
        if expected is not None and value != expected:
            err("defaults/house-defaults.yaml", f"unasked.{qid}: must equal the questionnaire default of {qid}")
        elif expected is None:
            err("defaults/house-defaults.yaml", f"unasked.{qid}: {qid} has no usable questionnaire default")
    for qid, q in qs.items():
        if q.get("ask_if") == "never" and q.get("default") and qid not in unasked:
            err("defaults/house-defaults.yaml", f"unasked.{qid}: never asked and has a default, so list it here")
        if qid in unasked and q.get("ask_if") != "never":  # the questionnaire asks it (#95)
            err("defaults/house-defaults.yaml", f"unasked.{qid}: {qid} is asked (ask_if: {q.get('ask_if')}), so it is not unasked")


def condition_problems(expr, qs) -> list[str]:
    """Why `expr` is not a valid condition (grammar of ADR 0007) over the questions `qs`; [] when it is."""
    import conditions

    if not isinstance(expr, str):
        return ["is missing"]
    try:
        groups = conditions.parse(expr)
    except ValueError as e:
        return [f"is invalid: {e}"]
    problems = []
    for ref, op, value in (c for g in groups for c in g):
        if ref not in qs:
            problems.append(f"references unknown question {ref}")
        elif op != "set":
            options = [str(o).lower() for o in qs[ref].get("options", [])]
            v = value.lower()
            if not any(v in o if op == "includes" else o.startswith(v) for o in options):
                problems.append(f"value {value!r} matches no option of {ref}")
    return problems


def check_ask_if() -> None:
    """Every question needs a parseable ask_if that references real ids and options; every `option_if` (ADR 0014)
    names real options of its question and holds valid conditions on other questions."""
    qs = questionnaire()
    if qs is None:
        return
    for qid, q in qs.items():
        for p in condition_problems(q.get("ask_if"), qs):
            err("data/questionnaire.yaml", f"{qid}: ask_if {p}")
        if "applies_if" in q:  # a never-asked default that only some projects have: shown only when it holds
            if q.get("ask_if") != "never":
                err("data/questionnaire.yaml", f"{qid}: applies_if is only for questions that are never asked")
            for p in condition_problems(q["applies_if"], qs):
                err("data/questionnaire.yaml", f"{qid}: applies_if {p}")
        note = q.get("note")  # shown with the question, word for word (#113)
        if "note" in q and not (isinstance(note, str) and note.strip() and "\n" not in note):
            err("data/questionnaire.yaml", f"{qid}: note must be one non-empty line of text")
        option_if = q.get("option_if")
        if option_if is None:
            continue
        if not isinstance(option_if, dict) or not option_if:
            err("data/questionnaire.yaml", f"{qid}: option_if maps option text to a condition")
            continue
        if q.get("type") not in ("single", "multi"):
            err("data/questionnaire.yaml", f"{qid}: option_if needs a single or multi question")
        for option, cond in option_if.items():
            if option not in (q.get("options") or []):
                err("data/questionnaire.yaml", f"{qid}: option_if names {option!r}, which is not an option (copy it exactly)")
            for p in condition_problems(cond, qs):
                err("data/questionnaire.yaml", f"{qid}: option_if for {option!r} {p}")
            if isinstance(cond, str) and not condition_problems(cond, qs):
                import conditions

                if qid in conditions.referenced_ids(cond):
                    err("data/questionnaire.yaml", f"{qid}: option_if for {option!r} names the question itself")


def check_agents(catalog: Path | None = None) -> None:
    """Every catalog agent has what generation needs, its `generate_if` is valid, and every J3 option has an entry."""
    catalog = catalog or ROOT / "agents/catalog.yaml"
    qs = questionnaire()
    if qs is None:
        return
    label = str(catalog.relative_to(ROOT)) if catalog.is_relative_to(ROOT) else catalog.name
    agents = (load_yaml(catalog) or {}).get("agents") or []
    names = set()
    for a in agents:
        name = a.get("name", "?")
        names.add(name)
        for field in ("role", "trigger", "model", "tools"):
            if not isinstance(a.get(field), str) or not a[field].strip():
                err(label, f"{name}: missing {field}")
        for p in condition_problems(a.get("generate_if"), qs):
            err(label, f"{name}: generate_if {p}")
    for option in (qs.get("J3") or {}).get("options", []):
        if option not in names:
            err(label, f"J3 option {option} has no catalog entry")


def check_install_set() -> None:
    """skills/install/install-set.json must be generated from defaults/plugins.yaml."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_install_set as b

    plan, problems = b.build()
    for p in problems:
        err("defaults/plugins.yaml", f"install: {p}")
    if not b.TARGET.exists() or b.TARGET.read_text() != b.render(plan):
        err("skills/install/install-set.json", "out of date; run scripts/build_install_set.py")


def git_ignored(paths: list[Path]) -> set[Path]:
    """The paths git ignores (a .gradle or node_modules cache a tool left behind). Outside a git work tree,
    or without git, nothing counts as ignored."""
    ignored: set[Path] = set()
    by_dir: dict[Path, list[Path]] = {}
    for p in paths:
        by_dir.setdefault(p.parent, []).append(p)
    for folder, group in by_dir.items():
        try:
            out = subprocess.run(
                ["git", "check-ignore", "-z", "--stdin"],
                cwd=folder,
                input=b"\0".join(p.name.encode("utf-8", "surrogateescape") for p in group),
                capture_output=True,
            )
        except FileNotFoundError:
            return set()
        if out.returncode == 0:
            names = {n for n in out.stdout.decode("utf-8", "surrogateescape").split("\0") if n}
            ignored |= {p for p in group if p.name in names}
    return ignored


def check_templates(templates: Path | None = None, packs_root: Path | None = None) -> None:
    """Every template under templates/ and stack-packs/*/files/ parses, uses only known ids, and has valid
    `{{#if}}` expressions."""
    templates = templates or ROOT / "templates"
    packs_root = packs_root or ROOT / "stack-packs"
    qs = questionnaire()
    if qs is None:
        return
    import packs
    import render

    known = set(qs) | {"project.name", "project.slug", "approved.date", "repo.stack"}
    known |= {f"pack.{n}" for n in packs.VALUE_NAMES} | {"pack.parts"}  # parts: apps repos (generate.py)
    # run_local.py: the README's run steps, an apps repo's Makefile, and the Compose targets
    known |= {
        "pack.run_steps",
        "pack.missing_parts",
        "pack.platform_apps",
        "pack.docker_doc",
        "pack.apps_phony",
        "pack.apps_setup",
        "pack.apps_make",
        "pack.compose_phony",
        "pack.compose_make",
        "pack.apps_seed",
        "pack.dir",
        "pack.apps_ci_setup",
        "pack.apps_e2e_setup",
        "pack.apps_docker",
        "pack.apps_format_dirs",  # run_local.apps_hooks: the hooks check only the apps a change touches (#96)
        "pack.apps_lint_dirs",
        "pack.apps_lefthook",
    }
    known |= {f"pack.apps_{t}" for t in ("lint", "format", "typecheck", "build", "test", "e2e")}
    try:  # the Terraform / OpenTofu starter's values (skills/bootstrap/scripts/infra.py, ADR 0025)
        import infra

        known |= infra.value_names()
    except (ImportError, OSError, KeyError) as e:
        err("skills/bootstrap/scripts/infra.py", f"cannot list the infra starter's values: {e}")
    # deploy.py (ADR 0026): the deploy, rollback and release workflows
    known |= {"pack.deploy"} | {
        f"pack.deploy_{n}"
        for n in (
            "target",
            "cloud",
            "todo",
            "hosted",
            "matrix",
            "main_app",
            "smoke_path",
            "migrate_app",
            "migrate",
            "migrate_json",
            "migrate_todo",
            "backup",
            "no_migrate",
            "apps",
            "platform",
            "runner",
        )
    }
    known |= {"pack.api_contract", "pack.api_repo"}  # generate.api_contract: where the API contract is (#166)
    found = [(templates, p) for p in templates.rglob("*")]
    found += [(packs_root, p) for files in packs_root.glob("*/files") for p in files.rglob("*")]
    found = [(t, p) for t, p in found if p.is_file() and p.name != ".DS_Store"]  # generation skips it too
    ignored = git_ignored([p for _, p in found])  # a build cache left by a tool is not a template
    for top, f in sorted((t, p) for t, p in found if p not in ignored):
        label = f"{top.name}/{f.relative_to(top)}"
        try:
            used = render.placeholders(f.read_text())
        except (render.RenderError, UnicodeDecodeError) as e:
            err(label, f"template: {e}")
            continue
        if re.search(r"\{\{\s*repo\.stack\s*\}\}", f.read_text()):
            err(label, "template: {{repo.stack}} is free text; write {{repo.stack|esc}}")
        for qid in sorted(used - known):
            err(label, f"template: unknown placeholder {qid}")


def check_packs(root: Path | None = None) -> None:
    """Every stack-packs/<id>/pack.yaml is valid and serves real D2 / C2 / E2 options."""
    qs = questionnaire()
    if qs is None:
        return
    import packs

    try:
        packs.load_packs(root or ROOT / "stack-packs", {o for qid in ("D2", "C2", "E2") for o in qs[qid]["options"]})
    except packs.PackError as e:
        for p in e.problems:
            err("stack-packs", p)


def main(argv: list[str]) -> int:
    files = [ROOT / a for a in argv if not a.startswith("--")] or tracked_files()
    check_privacy([f for f in files if f.exists()])
    if "--privacy-only" not in argv:
        check_manifests()
        check_skills()
        check_ids_and_defaults()
        check_ask_if()
        check_agents()
        check_install_set()
        check_templates()
        check_packs()
    if errors:
        print("\n".join(f"✗ {e}" for e in errors), file=sys.stderr)
        print(f"\n{len(errors)} problem(s).", file=sys.stderr)
        return 1
    print("✓ all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
