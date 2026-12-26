#!/usr/bin/env python3
"""Build skills/install/install-set.json from defaults/plugins.yaml.

defaults/plugins.yaml is the single source for what `buildstrata:install` puts on a machine.
Each item's `install:` block says how; this script copies only the fields the installer reads,
so the skill never parses YAML at run time (the installer is stdlib only).

  scripts/build_install_set.py          write the JSON
  scripts/build_install_set.py --check  exit 1 if the JSON is missing or out of date
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT / "skills" / "bootstrap" / "scripts"))
import conditions  # noqa: E402  (the questionnaire's condition grammar, ADR 0007; the installer reads the same)

SOURCE = ROOT / "defaults" / "plugins.yaml"
QUESTIONNAIRE = ROOT / "data" / "questionnaire.yaml"
TARGET = ROOT / "skills" / "install" / "install-set.json"

KINDS = {"plugin", "mcp", "cli", "skills", "manual", "builtin", "ci", "ours", "none"}
# Fields the installer reads for each kind (see skills/install/scripts/install.py).
FIELDS = {
    "plugin": ("plugins",),
    "mcp": ("mcp",),
    "cli": ("cli",),
    "skills": ("skills",),
}
MCP_KEYS = ("name", "transport", "url", "command", "args", "env", "when")
CLI_KEYS = ("macos", "linux", "windows", "check", "when", "version")
# Installers that can take an exact version (ADR 0017): their commands must pin `{version}`, which this build fills in.
PINNABLE = re.compile(r"^(npm install -g|gem install|go install|uv tool install)\b")
EXACT = re.compile(r"\d+\.\d+\.\d+(?:[.-][0-9A-Za-z.]+)?")
SIGNIN_KEYS = ("check", "unverifiable", "fix", "if_supported", "verifies", "note", "when")
SHELL_CHARS = re.compile(r"[;&|`$<>(){}\\'\"*?\n]")  # a sign-in check runs as plain words, never through a shell
REQUIREMENT_KEYS = ("min", "why", "when_needed")
VERSION = re.compile(r"\d+(?:\.\d+){0,2}")


def pin_errors(item_id, cli: dict) -> list[str]:
    """A command npm, gem, go or uv runs installs the item's `version`, exactly (ADR 0017)."""
    errors = []
    version = cli.get("version")
    if version is not None and not EXACT.fullmatch(str(version)):
        errors.append(f"id {item_id}: cli.version must be an exact version like 1.2.3, not {version!r}")
    for os_name in ("macos", "linux", "windows"):
        command = str(cli.get(os_name, ""))
        if not PINNABLE.search(command):
            continue
        if "@latest" in command or "{version}" not in command or version is None:
            errors.append(f"id {item_id}: cli.{os_name} must install {{version}} (set cli.version), never the latest")
    if version is not None and not any("{version}" in str(cli.get(o, "")) for o in ("macos", "linux", "windows")):
        errors.append(f"id {item_id}: cli.version is set but no command uses {{version}}")
    return errors


ALWAYS_WORDS = {"always", "must-have", "recommended", "each developer's machine"}
# A download run straight by a shell, in the spellings install docs use: `| bash`, `| /bin/sh`, `| sudo -E bash`,
# `| env zsh`, `| pwsh`, `| iex`, `iex (irm ...)`, `bash <(curl ...)`, `sh -c "$(curl ...)"`. A lint, not a sandbox:
# reviewers still read every install command.
SHELLS = r"(?:\S*/)?(?:ba|z|da|k|fi|c|tc)?sh|(?:\S*/)?(?:pwsh|powershell)(?:\.exe)?|iex|invoke-expression"
PIPE_TO_SHELL = re.compile(
    rf"\|\s*(?:sudo(?:\s+-\S+)*\s+|env(?:\s+-\S+)*\s+)*(?:{SHELLS})\b"
    r"|\b(?:iex|invoke-expression)\s*\("
    r"|[<$]\(\s*(?:curl|wget|irm|iwr|invoke-restmethod|invoke-webrequest)\b",
    re.I,
)
PARTS = ("backend", "web", "mobile")  # the repo parts a project-only item can serve (ADR 0014)
REQUIRES_KEYS = ("os", "commands", "why")
NEEDS = ("java", "node")  # tools buildstrata:doctor checks against `requirements` when a selected item needs them


def when_of(item: dict) -> str:
    """The condition the installer evaluates: `always`, `never`, or a condition in the questionnaire's grammar.
    `install.when` overrides the human wording in `install_when`. A project-only item is on when any of its
    parts' conditions is."""
    spec = item.get("install") or {}
    if isinstance(spec.get("project"), dict) and spec["project"]:
        return " or ".join(str(w) for w in spec["project"].values())
    text = str(spec.get("when") or item.get("install_when", "")).strip()
    if item.get("location") == "Not installed" or text.lower().startswith("not used"):
        return "never"
    text = re.sub(r"\s*\([^)]*\)", "", text).strip()  # drop notes in brackets
    low = text.lower()
    if low.startswith("always") or low in ALWAYS_WORDS:
        return "always"
    if low == "optional":
        return "never"  # installed only when asked for with --include
    return text


def same_condition(a: str, b: str) -> bool:
    """Whether two conditions have the same or-groups of and-clauses, in any order."""
    try:
        norm = [sorted(sorted(map(repr, g)) for g in conditions.parse(x)) for x in (a, b)]
    except ValueError:
        return False
    return norm[0] == norm[1]


def when_errors(item: dict, when: str, qids) -> list[str]:
    """Problems with a condition: it must parse, name real questions and, when `qids` maps ids to their options,
    compare with a value that some option starts with (or, for `includes`, contains)."""
    if when in ("always", "never"):
        return []
    try:
        groups = conditions.parse(when)
    except ValueError:
        return [f"id {item['id']}: cannot evaluate when '{when}'; give install.when as `QID = value` clauses joined by `and` / `or`"]
    errs = []
    for qid, op, value in (c for g in groups for c in g):
        if qid not in qids:
            errs.append(f"id {item['id']}: unknown question id {qid} in when")
        elif isinstance(qids, dict) and op != "set" and qids[qid]:
            v = value.lower()
            if not any(v in o.lower() if op == "includes" else o.lower().startswith(v) for o in qids[qid]):
                errs.append(f"id {item['id']}: '{value}' matches no option of {qid} in when")
    return errs


def entry(item: dict, qids: set[str]) -> tuple[dict | None, list[str]]:
    errors: list[str] = []
    spec = item.get("install")
    when = when_of(item)
    if spec is None:
        if when != "never" and not str(item.get("source", "")).startswith("Buildstrata"):
            errors.append(f"id {item['id']}: no install: block")
        return None, errors
    kind = spec.get("kind")
    if kind not in KINDS:
        return None, [f"id {item['id']}: unknown install kind {kind!r}"]
    if kind not in ("none", "builtin", "ci", "ours"):
        errors += when_errors(item, when, qids)
    out = {"id": item["id"], "name": item["name"], "when": when, "kind": kind}
    for key in ("upstream", "license"):
        if spec.get(key):
            out[key] = spec[key]
    for field in FIELDS.get(kind, ()):
        if field not in spec:
            errors.append(f"id {item['id']}: kind {kind} needs {field}")
    # An item may carry several parts (a plugin plus its MCP server and CLI); the installer installs each one present.
    if kind not in ("none", "builtin", "ci", "ours", "manual"):
        for field in ("marketplace", "plugins", "mcp", "cli", "skills"):
            if field not in spec:
                continue
            value = spec[field]
            if field == "mcp":
                value = (
                    [{k: m[k] for k in MCP_KEYS if k in m} for m in value]
                    if isinstance(value, list)
                    else {k: value[k] for k in MCP_KEYS if k in value}
                )
            elif field == "cli":
                value = {k: value[k] for k in CLI_KEYS if k in value}
                errors += pin_errors(item["id"], value)
                if value.get("version"):
                    value = {
                        k: (str(v).replace("{version}", str(value["version"])) if k in ("macos", "linux", "windows") else v)
                        for k, v in value.items()
                    }
                for name in ("macos", "linux", "windows", "check"):  # check runs in a shell too
                    if PIPE_TO_SHELL.search(str(value.get(name, ""))):
                        errors.append(f"id {item['id']}: cli.{name} runs a download in a shell; make it a manual step")
                if SHELL_CHARS.search(str(value.get("check", ""))):  # doctor runs it without a shell
                    errors.append(f"id {item['id']}: cli.check must be plain words and flags, with no shell characters")
            elif field == "skills" and not re.fullmatch(r"[0-9a-f]{40}", str(value.get("ref", ""))):
                errors.append(f"id {item['id']}: skills.ref must pin a full commit SHA")
            out[field] = value
            parts = value if isinstance(value, list) else [value]
            for part in parts:
                if isinstance(part, dict) and part.get("when"):
                    errors += when_errors(item, part["when"], qids)
    if spec.get("signin"):  # read-only sign-in checks for buildstrata:doctor (ADR 0013)
        out["signin"] = []
        for s in spec["signin"]:
            if not (isinstance(s, dict) and (s.get("check") or s.get("unverifiable")) and s.get("fix")):
                errors.append(f"id {item['id']}: each signin needs check (or unverifiable) and fix")
                continue
            if PIPE_TO_SHELL.search(str(s.get("check", ""))):
                errors.append(f"id {item['id']}: signin.check runs a download in a shell")
            elif SHELL_CHARS.search(str(s.get("check", ""))):
                errors.append(f"id {item['id']}: signin.check must be plain words and flags, with no shell characters")
            if s.get("when"):
                errors += when_errors(item, s["when"], qids)
            out["signin"].append({k: s[k] for k in SIGNIN_KEYS if k in s})
    if "project" in spec:  # project-only (ADR 0014): {part: condition}, installed into the repos holding the part
        project = spec["project"]
        if not isinstance(project, dict) or not project or set(project) - set(PARTS):
            errors.append(f"id {item['id']}: install.project maps parts ({', '.join(PARTS)}) to conditions")
        else:
            for cond in project.values():
                errors += when_errors(item, str(cond), qids)
            out["project"] = {k: str(v) for k, v in project.items()}
            # install_when is what people read; the installer goes by project. They must say the same thing.
            said = when_of({**item, "install": {k: v for k, v in spec.items() if k != "project"}})
            if not same_condition(said, " or ".join(str(v) for v in project.values())):
                errors.append(
                    f"id {item['id']}: install_when ({said!r}) and install.project ({' or '.join(map(str, project.values()))!r})"
                    " must give the same condition"
                )
    if "requires" in spec:  # what the machine must have, or the item is skipped with a line in the report
        req = spec["requires"]
        if not isinstance(req, dict) or set(req) - set(REQUIRES_KEYS) or req.get("os") not in (None, "macos", "linux", "windows"):
            errors.append(f"id {item['id']}: install.requires takes os (macos | linux | windows), commands and why")
        else:
            out["requires"] = {k: req[k] for k in REQUIRES_KEYS if k in req}
    if "needs" in spec:
        if not (isinstance(spec["needs"], list) and set(spec["needs"]) <= set(NEEDS)):
            errors.append(f"id {item['id']}: install.needs lists tools from {', '.join(NEEDS)}")
        else:
            out["needs"] = list(spec["needs"])
    if "retired" in spec:  # plugin ids an earlier plan installed user-wide; the installer tells how to remove them
        ret = spec["retired"]
        if not (isinstance(ret, list) and ret and all(isinstance(x, str) and re.fullmatch(r"[\w.-]+@[\w.-]+", x) for x in ret)):
            errors.append(f"id {item['id']}: install.retired lists plugin ids as name@marketplace")
        else:
            out["retired"] = list(ret)
    if spec.get("optional"):  # a manual item the person may skip: listed as optional, never as a problem (ADR 0019)
        if kind != "manual":
            errors.append(f"id {item['id']}: only a manual item can be optional")
        out["optional"] = True
    if spec.get("settings"):  # JSON settings the installer merges, e.g. a telemetry opt-out
        out["settings"] = spec["settings"]
    if spec.get("after_install"):
        out["after_install"] = list(spec["after_install"])
        for step in out["after_install"]:
            if isinstance(step, dict):
                errors += when_errors(item, step.get("when", ""), qids)
    return out, errors


def build() -> tuple[dict, list[str]]:
    data = yaml.safe_load(SOURCE.read_text())
    qn = yaml.safe_load(QUESTIONNAIRE.read_text())
    qids = {q["id"]: [str(o) for o in q.get("options") or []] for sec in qn["sections"] for q in sec.get("questions", [])}
    items, errors = [], []
    requirements = {}
    for tool, r in (data.get("requirements") or {}).items():
        if not (isinstance(r, dict) and VERSION.fullmatch(str(r.get("min", "")))):
            errors.append(f"requirements.{tool}: min must be a version such as 3.11")
            continue
        unknown = sorted(set(r) - set(REQUIREMENT_KEYS))
        if unknown:
            errors.append(f"requirements.{tool}: unknown keys {', '.join(unknown)}")
        if "when_needed" in r and not isinstance(r["when_needed"], bool):
            errors.append(f"requirements.{tool}: when_needed must be true or false")
        requirements[tool] = {k: r[k] for k in REQUIREMENT_KEYS if k in r}
    for item in data["items"]:
        e, errs = entry(item, qids)
        errors += errs
        if e is not None:
            items.append(e)
    return {"version": 1, "generated_from": "defaults/plugins.yaml", "requirements": requirements, "items": items}, errors


def render(plan: dict) -> str:
    return json.dumps(plan, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    plan, errors = build()
    for e in errors:
        print(f"install-set: {e}", file=sys.stderr)
    text = render(plan)
    if "--check" in sys.argv[1:]:
        if not TARGET.exists() or TARGET.read_text() != text:
            print("install-set: skills/install/install-set.json is out of date; run scripts/build_install_set.py", file=sys.stderr)
            return 1
        return 1 if errors else 0
    TARGET.write_text(text)
    print(f"wrote {TARGET.relative_to(ROOT)} ({len(plan['items'])} items)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
