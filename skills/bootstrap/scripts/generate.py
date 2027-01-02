#!/usr/bin/env python3
"""Generate the repos of an approved project profile.

    generate.py --profile project-profile.yaml --out DIR [--root PLUGIN_ROOT] [--dry-run]

For each entry of `repos` in the profile: create the folder (`git init` when it is not a repo yet),
render the templates, copy the profile, the workspace requirements and estimate (`docs/estimation/`, not its `actuals/`),
write `.buildstrata/manifest.json`.
Prints a JSON report; exits 1 with the problems on stderr when the profile is not ready.

`--dry-run` prints the same report and writes nothing: no folder, no `git init`, no `.gitignore`, no manifest, no
`.buildstrata-new` copy. It also accepts a draft profile that passes `questionnaire.py check --ready`, so bootstrap can
show it before approval; a real run still needs `status: approved`. Its report adds `"dry_run": true` and
`"gitignore"`, the lines it would add to the output folder's `.gitignore`; each repo adds `unchanged` (files it would
render to the same bytes) and `held` (the parts, `<prefix><pack id>`, whose template starter is held back because an
app is already there).

Template layout under `templates/`:
    common/**              into every repo
    kind/<kind>/**         into the repo root, or into `apps/<kind>/` of a `kind: apps` repo (one per part)
    holds/<kind>/**        into the repo ROOT of every repo that holds that part: a `kind: <kind>` repo, or an apps repo
                           with the part. For files that must sit at the root (`.github/`) but belong to one part (E2E)
    adr/*.md.tmpl          into `docs/adr/` of every repo, only when the workspace has no `docs/adr/*.md` of its own;
                           when it has, those files are copied once instead (the architect's decisions, not skeletons).
                           Only files directly in `docs/adr/` count: ADRs set aside in a subfolder (`docs/adr/superseded/`)
                           are neither copied nor a reason to skip the skeletons.
                           Each skeleton renders only when I6 is "ADRs in repo" or "Both" and the answer it records is set,
                           so with I6 = "Confluence / Notion" no skeleton is written (copied workspace ADRs are not gated).
    stack-packs/<id>/files/**  (beside `templates/`, not in it) with our layer, for a backend or web part whose stack
                           has a pack: the repo root, or `apps/<kind>/`. The stack is the repo's `stack`, or for an apps
                           repo D2 (backend part) and C2 (web part). A pack's own files see its `{{pack.<name>}}` values;
                           the other templates see them in a backend or web repo. A `kind: apps` repo's shared templates see
                           only `{{pack.parts}}`, the apps that have a pack.
                           A `create.kind: template` pack's starter (`create.starter`; every file when it is left out)
                           is skipped where the part has an app we did not write: an app file (APP_FILES), and none of
                           the starter in the manifest. The pack's other files are written as usual. That is decided at
                           the first render and recorded in the manifest, `starters[<prefix>][<pack id>]` = "written" or
                           "held"; a recorded part is never decided again.
    a file name ending in `.tmpl` loses the suffix; a template with text that renders empty is skipped;
    a template that is empty to begin with (a `.gitkeep`) is written as an empty file.
    Generated files get mode 0o755 when they start with `#!` and 0o644 otherwise, whatever the template's mode.

Prose slots: `<!-- buildstrata:prose <slot>: <brief> -->` body `<!-- /buildstrata:prose -->`. Generation writes
the body empty; Claude fills it later and a re-run keeps the filled body. The manifest hash of a file is the
SHA-256 of `normalize(text)`, so filling a slot is not a human edit.

Re-runs, per file: unchanged since the manifest -> render again (filled prose carried over by slot name);
changed by a person -> leave it and write `<file>.buildstrata-new` beside it; missing -> render it.
A file in the old manifest that the new answers no longer produce is listed under `stale` and left on disk.

Agents: when `agents/catalog.yaml` sits beside the templates folder, each agent named in J3 is written to
`.claude/agents/<name>.md` in every repo if its `generate_if` holds; one that does not goes to `skipped`.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import env_example  # noqa: E402
import infra  # noqa: E402
import notices  # noqa: E402
import repo_tools  # noqa: E402
import run_local  # noqa: E402
import setup_files  # noqa: E402
import yaml  # noqa: E402
from conditions import evaluate  # noqa: E402
from deploy import deploy_values  # noqa: E402
from packs import (  # noqa: E402
    UNSAFE_PARTS,
    PackError,
    coverage_plan,
    coverage_values,
    coverage_wanted,
    load_coverage_targets,
    load_packs,
    pack_for,
    pack_values,
)
from questionnaire import check_profile, confirmed_answers, load_defaults, load_questions, load_yaml_file  # noqa: E402
from render import RenderError, render  # noqa: E402

DEFAULT_ROOT = HERE.parents[2]
KINDS = ("backend", "web", "mobile", "infra")
STACK_QUESTION = {
    "backend": "D2",
    "web": "C2",
    "mobile": "E2",
    "infra": "F1",
}  # the parts a stack pack can serve, and who names an apps repo's stack
PROFILE_HEADER = "# Generated from the workspace copy. Change that one and re-run bootstrap.\n"
MANIFEST = ".buildstrata/manifest.json"
REQUIREMENTS_DEST = "docs/requirements/"
APPS_GITIGNORE = """# The root of a repo with several apps; each app's own .gitignore is in apps/<kind>/.
.DS_Store
.env
.env.*
!.env.example
.idea/
.vscode/
node_modules/
.venv/
__pycache__/
coverage/
*.log
"""
COMPOSE_FILE = "docker-compose.yml"  # run_local.py, ADR 0023
TOOLS_JSON, CHECK_TOOLS = ".buildstrata/tools.json", "scripts/check-tools.sh"  # see repo_tools.py


def _uses_mise(profile: dict) -> bool:
    """I11 chose mise: `make setup` installs the programs through mise (the repo's .tool-versions)."""
    return str((confirmed_answers(profile).get("I11") or {}).get("value") or "").startswith("mise")


# The coverage gate (#54): the target and scope, and the check CI and `make coverage` run (check_coverage.py).
COVERAGE_JSON, CHECK_COVERAGE = ".buildstrata/coverage.json", "scripts/check-coverage.py"
CHECK_COVERAGE_SOURCE = Path(__file__).resolve().parent / "check_coverage.py"
WRITTEN, HELD = "written", "held"  # what the manifest records about a template pack's starter in one part
# one of these means the app was made already, by hand or otherwise
APP_FILES = (
    "pyproject.toml",
    "package.json",
    "manage.py",
    "Gemfile",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "go.mod",
    "Cargo.toml",
    "pubspec.yaml",
    "composer.json",
)
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

PROSE = re.compile(
    r"(?P<open><!-- buildstrata:prose (?P<slot>[^\s:]+): (?P<brief>[^\n]*?) -->)"
    r"(?P<body>.*?)"
    r"(?P<close><!-- /buildstrata:prose -->)",
    re.DOTALL,
)
OPEN = re.compile(r"<!-- buildstrata:prose (?P<slot>[^\s:]+): [^\n]*? -->")
CLOSE = "<!-- /buildstrata:prose -->"
EMPTY_BODY = "\n"  # an emptied slot is `<opener>\n<closer>`


class GenerateError(ValueError):
    """The profile or the templates cannot be generated from; `problems` lists why."""

    def __init__(self, problems):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        super().__init__("; ".join(self.problems))


def normalize(text: str) -> str:
    """The text with every prose body emptied to one newline: `<opener>\\n<closer>`."""
    return PROSE.sub(lambda m: m.group("open") + EMPTY_BODY + m.group("close"), text)


def check_slots(text: str, name: str) -> None:
    """Every prose opener needs its closer before the next opener."""
    openers = list(OPEN.finditer(text))
    for i, o in enumerate(openers):
        end = openers[i + 1].start() if i + 1 < len(openers) else len(text)
        if CLOSE not in text[o.end() : end]:
            raise GenerateError(f"{name}: prose slot {o.group('slot')!r} has no closing {CLOSE}")


def digest(text: str) -> str:
    return hashlib.sha256(normalize(text).encode("utf-8")).hexdigest()


def carry_prose(rendered: str, existing: str) -> str:
    """`rendered` with the non-empty prose bodies of `existing` put back, matched by slot name."""
    filled = {m.group("slot"): m.group("body") for m in PROSE.finditer(existing) if m.group("body").strip()}
    return PROSE.sub(lambda m: m.group("open") + filled.get(m.group("slot"), m.group("body")) + m.group("close"), rendered)


def empty_slots(text: str) -> list[tuple[str, str]]:
    return [(m.group("slot"), m.group("brief")) for m in PROSE.finditer(text) if not m.group("body").strip()]


# ---- validation -------------------------------------------------------------------------------------------


def repo_path_problems(repos) -> list[str]:
    if not isinstance(repos, list) or not repos:
        return ["repos: the profile lists no repos"]
    problems, seen = [], []
    for i, repo in enumerate(repos):
        label = f"repos[{i}]"
        if not isinstance(repo, dict):
            problems.append(f"{label}: must be a mapping with name, kind, stack and path")
            continue
        label = f"repos[{i}] ({repo.get('name')})"
        if repo.get("kind") not in KINDS + ("apps",):
            problems.append(f"{label}: kind {repo.get('kind')!r} must be one of " + " | ".join(KINDS + ("apps",)))
        path = repo.get("path")
        if not isinstance(path, str) or not path.strip():
            problems.append(f"{label}: path is missing")
            continue
        norm = PurePosixPath(os.path.normpath(path.replace("\\", "/")))
        unsafe = any(part.rstrip(" .").casefold() in UNSAFE_PARTS for part in norm.parts)
        if path.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", path) or ".." in norm.parts or unsafe:
            problems.append(f"{label}: path {path!r} is outside the output folder (absolute, `..` or `.git`)")
        elif any(part.lstrip().startswith("-") for part in norm.parts):  # git and other tools would read it as an option
            problems.append(f"{label}: path {path!r} has a part that starts with `-`; rename it")
        elif str(norm) == ".":
            problems.append(f"{label}: path {path!r} is the output folder itself")
        else:
            repo["path"] = str(norm)  # from here on only the normalised, validated path is used
            seen.append((label, norm))
    for i, (a_label, a) in enumerate(seen):
        for b_label, b in seen[i + 1 :]:
            if a == b or a in b.parents or b in a.parents:
                problems.append(f"{b_label}: path {str(b)!r} overlaps the path of {a_label}")
    return problems


def project_problems(project) -> list[str]:
    """The slug names folders and goes into recipe lines, so it is strictly [a-z0-9-]; the name may not hold control characters."""
    if not isinstance(project, dict):
        return ["project: the profile has no `project` with a name and a slug"]
    problems = []
    slug, name = project.get("slug"), project.get("name")
    if not isinstance(slug, str) or not SLUG.fullmatch(slug):
        problems.append(f"project.slug: {slug!r} must be lower-case letters and digits joined by single hyphens (like `my-app`)")
    if not isinstance(name, str) or not name.strip():
        problems.append("project.name: is missing")
    elif any(unicodedata.category(c) == "Cc" for c in name):
        problems.append("project.name: must not contain control characters or line breaks")
    return problems


def expression_problems(profile: dict) -> list[str]:
    """`${{` is left alone by the renderer so workflows can use GitHub Actions expressions; profile text must not bring one in."""
    found = []

    def walk(value, where):
        if isinstance(value, str):
            if "${{" in value:
                found.append(f"{where}: contains `${{{{`, which GitHub would run as an expression in a workflow; remove it")
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, f"{where}[{i}]")
        elif isinstance(value, dict):
            for k, v in value.items():
                walk(v, f"{where}.{k}")

    for key in ("answers", "project", "repos"):
        walk(profile.get(key), key)
    return found


ASCII_LETTERS = str.maketrans(
    {"ø": "o", "Ø": "o", "ß": "ss", "æ": "ae", "Æ": "ae", "œ": "oe", "Œ": "oe", "đ": "d", "Đ": "d", "ł": "l", "Ł": "l", "þ": "th", "ð": "d"}
)


def slug_of(name: str) -> str:
    """The slug approval derives from A1 (references/profile.md): ASCII, lower case, other runs turned into one `-`."""
    plain = unicodedata.normalize("NFKD", name.translate(ASCII_LETTERS))
    ascii_name = plain.encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")


def draft_project(profile: dict) -> None:
    """A draft gets `project` and `approved_at` only at approval; fill them in memory the way approval will, for a preview.

    When A1 gives no slug (no Latin letters or digits), the person is asked for one at approval: a `project` already
    in the draft is kept, and otherwise the preview uses the slug `project` as a stand-in. A malformed A1 is left
    for the ready check to report."""
    answers = profile.get("answers")
    a1 = answers.get("A1") if isinstance(answers, dict) else None
    name = a1.get("value") if isinstance(a1, dict) else None
    if not isinstance(name, str) or not name.strip():
        return
    if slug_of(name):
        profile["project"] = {"name": name, "slug": slug_of(name)}
    elif not isinstance(profile.get("project"), dict):
        profile["project"] = {"name": name, "slug": "project"}
    # templates print the approval day ({{approved.date}}); a draft has none yet, so the preview shows today's
    if not profile.get("approved_at"):  # absent, or null as references/profile.md shows a draft (#131)
        profile["approved_at"] = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate(profile, root: Path, draft_ok: bool = False) -> list[str]:
    """Problems that stop generation. `draft_ok`: a draft that passes the ready check is enough (a dry run); its
    `project` is derived from A1 as approval will write it (changes only the dict in memory)."""
    if not isinstance(profile, dict) or not profile:
        return ["profile: empty or not a mapping"]
    if draft_ok and profile.get("status") in (None, "draft"):
        draft_project(profile)
    if profile.get("status") != "approved" and not (draft_ok and profile.get("status") in (None, "draft")):
        return [f"status: {profile.get('status')!r}; generation needs an approved profile (status: approved)"]
    if found := expression_problems(profile):
        return found
    problems = check_profile(
        load_questions(root / "data" / "questionnaire.yaml"),
        profile,
        load_defaults(root / "defaults" / "house-defaults.yaml"),
        ready=True,
    )
    if problems:
        return problems
    by_hand = profile.get("by_hand") or []
    if not isinstance(by_hand, list) or any(k not in STACK_QUESTION for k in by_hand):
        problems = [f"by_hand: must be a list of {', '.join(STACK_QUESTION)}"]
    return problems + project_problems(profile.get("project")) + repo_path_problems(profile.get("repos"))


# ---- templates --------------------------------------------------------------------------------------------


def _git_ignored(base: Path, files: list[Path]) -> set[Path]:
    """The files under `base` that git ignores, such as a .gradle or node_modules cache a tool left in a pack's
    files. Outside a git work tree (an installed plugin), or without git, nothing counts as ignored."""
    if not files:
        return set()
    rel = {f.relative_to(base).as_posix(): f for f in files}
    try:
        out = subprocess.run(
            ["git", "check-ignore", "-z", "--stdin"],
            cwd=base,
            input="\0".join(rel).encode("utf-8", "surrogateescape"),
            capture_output=True,
        )
    except FileNotFoundError:
        return set()
    if out.returncode != 0:
        return set()
    return {rel[n] for n in out.stdout.decode("utf-8", "surrogateescape").split("\0") if n in rel}


def _tree(base: Path, prefix: str):
    """Yield (destination relpath, template file) for every file under `base`, except the ones git ignores."""
    found = [f for f in sorted(base.rglob("*")) if f.is_file() and f.name != ".DS_Store"]
    ignored = _git_ignored(base, found)
    for f in found:
        if f in ignored:
            continue
        rel = f.relative_to(base).as_posix()
        if rel.endswith(".tmpl"):
            rel = rel[: -len(".tmpl")]
        yield prefix + rel, f


SHOPIFY_APP = "A12 = Shopify app and P10 = Shopify CLI"  # stack-packs/shopify-app's `when`; a test compares them
# Answers that add to another part instead of making an app of their own (#119): what is added, in words
ADDITIONS = {
    "pages": "the web pages, served by the backend (server-rendered)",
    "pwa": "what makes the web app installable (PWA)",
}


def additions(profile: dict) -> dict[str, str]:
    """{addition: the kind of part that gets it}, from C2 = "Server-rendered by the backend" and E2 = "PWA only".
    A PWA needs a web app: without one (C1 = No) it is a part of its own, with no tested starter."""
    answers = confirmed_answers(profile)
    if not evaluate("C1 = Yes", answers):
        return {}
    found = {}
    # a Shopify app is its own web app, whatever C2 says (stack-packs/shopify-app, `when`)
    if evaluate("C2 = Server-rendered by the backend", answers) and not evaluate(SHOPIFY_APP, answers):
        found["pages"] = "backend"
    if evaluate("E1 = Yes and E2 = PWA only", answers):
        found["pwa"] = "backend" if "pages" in found else "web"
    return found


def platform_apps(profile: dict) -> list[str]:
    """The platforms the product runs on (A12) that no starter serves, as the person named them (#119)."""
    answers = confirmed_answers(profile)
    chosen = answers.get("A12") or {}
    value = chosen.get("value") or []
    names = [chosen.get("other") or v if v == "Other" else v for v in (value if isinstance(value, list) else [value])]
    served = evaluate(SHOPIFY_APP, answers)
    names = [" ".join(str(n).split()) for n in names if not (served and n == "Shopify app")]
    return [n for n in names if not n.startswith("Standalone")]


def platform_host(profile: dict) -> str | None:
    """The name of the one repo whose README names those platforms: the apps repo, else the backend's, and so on."""
    kinds = {r["kind"]: r["name"] for r in reversed(profile["repos"])}
    return next((kinds[k] for k in ("apps", "backend", "web", "mobile", "infra") if k in kinds), None)


def parts_of(repo: dict, profile: dict) -> list[tuple[str, str]]:
    """(kind, destination prefix) for each part this repo holds."""
    if repo["kind"] != "apps":
        return [(repo["kind"], "")]
    answers = confirmed_answers(profile)
    gate = lambda qid: (answers.get(qid) or {}).get("value") == "Yes"  # noqa: E731
    added = additions(profile)
    kinds = ["backend"] + (["web"] if gate("C1") and "pages" not in added else [])
    kinds += ["mobile"] if gate("E1") and "pwa" not in added else []
    kinds += ["infra"] if infra.target(repo, profile) and infra.unserved(profile) else []
    return [(k, f"apps/{k}/") for k in kinds]


def additions_of(repo: dict, profile: dict) -> list[tuple[str, str]]:
    """(addition, prefix of the app that gets it) for each addition to an app of this repo."""
    prefixes = dict(parts_of(repo, profile))
    return [(name, prefixes[kind]) for name, kind in additions(profile).items() if kind in prefixes]


def part_stack(repo: dict, profile: dict, kind: str) -> str | None:
    """The stack of a part as the person named it: the option text, or what they typed for "Other" (#119)."""
    chosen = confirmed_answers(profile).get(STACK_QUESTION.get(kind, "")) or {}
    # an apps repo's `stack` is one line for all parts, so each part's stack is the answer that chose it
    stack = chosen.get("value") if repo["kind"] == "apps" else repo.get("stack")
    # typed text goes into README lines and is compared with a pack's `matches`: always one line
    return " ".join(str(chosen.get("other") or stack).split()) if stack == "Other" else stack


def named_repo(repo: dict, profile: dict) -> dict:
    """The repo with "Other" in its `stack` replaced by what the person typed, for the text its files show (#119)."""
    if "Other" not in str(repo.get("stack") or "").split(" + "):
        return repo
    stacks = [part_stack(repo, profile, kind) for kind, _ in parts_of(repo, profile) if kind in STACK_QUESTION]
    return {**repo, "stack": " + ".join(s for s in stacks if s) or repo["stack"]}


NO_STARTER_HELP = (
    "Buildstrata has no tested starter for this, and none was made for this project. To have Claude generate it, run "
    "`/buildstrata:bootstrap` again in the workspace folder (the one with the original `project-profile.yaml`). Or create it "
    "with the framework's own tool, then add its commands to the Makefile and to CI."
)
BY_HAND_HELP = (
    "You chose to create it by hand: use the framework's own tool, then add its commands to the Makefile and to CI. To have "
    "Claude generate it instead, take it out of `by_hand` in the original `project-profile.yaml`, then run "
    "`/buildstrata:bootstrap` again in that folder."
)


def missing_parts(repo: dict, profile: dict, parts: list[tuple[str, str]], served: list[tuple[dict, str]]) -> str:
    """README lines naming each app this repo should hold and has no starter for, as the person named it (#119)."""
    there = {prefix for _, prefix in served}
    chosen = profile.get("by_hand") or []
    lines: dict[str, list[str]] = {}
    for kind, prefix in parts:
        if kind in STACK_QUESTION and kind != "infra" and prefix not in there:  # infra.py names the infrastructure
            where = f"`{prefix}`" if prefix else "This repo"
            line = f"- {where}: the {kind} app ({part_stack(repo, profile, kind) or 'no stack chosen'})."
            lines.setdefault(BY_HAND_HELP if kind in chosen else NO_STARTER_HELP, []).append(line)
    return "\n\n".join("\n".join(found) + "\n\n" + text for text, found in lines.items())


def api_contract(repo: dict, profile: dict, packs: dict) -> dict[str, str]:
    """`pack.api_contract` (the committed OpenAPI document, with its app folder) and, for a repo that only calls the
    API, `pack.api_repo` (the repo that serves it), so every repo can say where the contract is (#166)."""
    if repo["kind"] not in ("backend", "web", "mobile", "apps"):  # infrastructure does not call the API
        return {}
    for other in [repo] + [r for r in profile.get("repos") or [] if r.get("name") != repo.get("name")]:
        for pack, prefix in packs_of(other, profile, packs):
            if prefix == "apps/backend/" or (not prefix and other["kind"] == "backend"):
                found = {"pack.api_contract": prefix + pack["contract"]} if pack.get("contract") else {}
                return found if other is repo else {**found, "pack.api_repo": str(other["name"])}
    return {}


def packs_of(repo: dict, profile: dict, packs: dict) -> list[tuple[dict, str]]:
    """(pack, destination prefix) for each part of this repo whose stack has a pack."""
    answers = confirmed_answers(profile)
    found = []
    for kind, prefix in parts_of(repo, profile):
        if kind not in STACK_QUESTION or (kind == "infra" and not infra.unserved(profile)):
            continue
        stack = part_stack(repo, profile, kind)
        # the answers also pick between packs of one stack (a pack's `when`, such as D1 = Kotlin)
        if pack := pack_for(stack, packs, answers):
            found.append((pack, prefix))
    return found


def load_stack_packs(root: Path, workspace: Path | None = None) -> dict:
    """The plugin's stack packs, with `matches` checked against the D2 and C2 options, plus the packs made for this
    project in the workspace's own stack-packs/ (ADR 0047). Those serve only what no tested starter serves."""
    questions = load_questions(root / "data" / "questionnaire.yaml")
    options = {o for q in questions if q["id"] in STACK_QUESTION.values() for o in q["options"]}
    try:
        ours = load_packs(root / "stack-packs", options)
        folder = workspace / "stack-packs" if workspace else None
        if folder is None or not folder.is_dir() or folder.resolve() == (root / "stack-packs").resolve():
            return ours
        if folder.is_symlink():
            raise GenerateError([f"{folder}: is a symlink; the project's packs must be a real folder"])
        made = load_packs(folder, project=True)
    except PackError as e:
        raise GenerateError(e.problems) from e
    served = {m: pid for pid, pack in ours.items() for m in pack["matches"]}
    problems = [f"{folder / pid}: {pid} is a tested starter; give the project's pack another id" for pid in made if pid in ours]
    for pid, pack in made.items():
        problems += [f"{folder / pid}: matches {m!r} is already served by {served[m]}" for m in pack["matches"] if m in served]
    if problems:
        raise GenerateError(problems)
    return ours | made


def container_problems(profile: dict, packs: dict) -> list[str]:
    """What the project's own packs lack to run in Docker when F11 asks for it: without a Dockerfile `make up` and the
    CI image build fail, and without a health check the apps that wait for this one never start."""
    if not run_local.full_stack(confirmed_answers(profile)):
        return []
    used = {p["id"]: p for repo in profile["repos"] for p, _ in packs_of(repo, profile, packs) if p.project and p.get("health")}
    out = []
    for pid, pack in used.items():
        if not any((pack.folder / "files" / name).is_file() for name in ("Dockerfile", "Dockerfile.tmpl")):
            out.append(f"stack-packs/{pid}/files/Dockerfile: missing; F11 runs the apps in Docker")
        spec = pack.get("compose") or {}
        if not (spec.get("healthcheck") or run_local.default_healthcheck(spec.get("image") or "", pack["health"])):
            out.append(f"stack-packs/{pid}/pack.yaml: compose.healthcheck: missing; F11 runs the apps in Docker")
    return out


def app_file(folder: Path, ours: set[str] = frozenset(), pack: dict | None = None) -> str | None:
    """The file in `folder` that says an app is already there, if any; the names in `ours` do not say that. A mise
    pack names its own such file (`toolchain.manifest`)."""
    own = (pack or {}).get("toolchain", {}).get("manifest")
    return next((name for name in (*APP_FILES, *([own] if own else [])) if name not in ours and os.path.lexists(folder / name)), None)


def written(repo_dir: Path, prefix: str) -> set[str]:
    """The files under `prefix` that generate.py wrote, by the repo's manifest; none when it cannot be read
    (preflight reports a bad manifest before anything is written)."""
    try:
        files = json.loads((repo_dir / MANIFEST).read_text(encoding="utf-8"))["files"]
        return {rel[len(prefix) :] for rel in files if rel.startswith(prefix)}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def recorded_starter(repo_dir: Path, prefix: str, pack: dict) -> str | None:
    """WRITTEN or HELD as the manifest records it for this pack and part; None when there is no record to read
    (preflight reports a bad one)."""
    try:
        record = json.loads((repo_dir / MANIFEST).read_text(encoding="utf-8"))["starters"][prefix][pack["id"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return record if record in (WRITTEN, HELD) else None


def is_starter(pack: dict, rel: str) -> bool:
    """True when `rel`, a path in the part folder, is the pack's app code. A pack with no `create.starter` is all app code."""
    globs = pack["create"].get("starter")
    return globs is None or any(fnmatchcase(rel, g) for g in globs)


def holds_back(repo_dir: Path, prefix: str, pack: dict) -> bool:
    """True when the template pack's starter must not be written into the part `prefix`: an app we did not write is
    there. The manifest's record decides when it has one, so a later change to `create.starter` changes nothing.
    Without one (first render, or an older manifest): once the manifest lists any of the starter's files for the
    part, it is ours and is never held back."""
    if record := recorded_starter(repo_dir, prefix, pack):
        return record == HELD
    ours = written(repo_dir, prefix)
    files = pack.folder / "files"
    if files.is_dir() and any(rel in ours and is_starter(pack, rel) for rel, _ in _tree(files, "")):
        return False
    return app_file(repo_dir / prefix, ours, pack) is not None


def plan_repo(
    repo: dict,
    profile: dict,
    templates: Path,
    profile_text: str,
    skeletons: bool = True,
    agents: tuple[dict, list[str], dict] = ({}, [], {}),
    packs: dict | None = None,
    repo_dir: Path | None = None,
    starters: dict | None = None,
) -> tuple[dict, list[str]]:
    """{relpath: (content, mode)} for one repo and the relpaths skipped: rendered empty, or held back. Writes nothing.

    `skeletons` is False when the workspace brings its own ADRs: the ADR skeletons are then not rendered.
    `packs` is what load_packs returns; None means no stack packs.
    `repo_dir` is where the repo will be written. A template pack's part that `holds_back` names gets none of the
    pack's starter, except files the manifest shows we already wrote. `starters`, when given, is filled with
    {prefix: {pack id: WRITTEN or HELD}} for the template packs, for the manifest."""
    repo = named_repo(repo, profile)
    sources: dict[str, tuple] = {}  # relpath -> (template file, its name in errors, the pack values it sees)
    parts = parts_of(repo, profile)
    folders = [(templates / "common", "")] + [(templates / "kind" / k, prefix) for k, prefix in parts]
    folders += [(templates / "holds" / k, "") for k, _ in parts]
    if skeletons:
        folders.append((templates / "adr", "docs/adr/"))
    served = packs_of(repo, profile, packs or {})
    # Root templates of an apps repo get no `pack.*`: they run from the repo root, a pack's project is in apps/<kind>/.
    # Such a repo gets only `pack.parts`, so those templates can say where each app's commands are.
    repo_values = None
    coverage = None  # one pack, one repo: an apps repo's parts have no gate yet (the README says so)
    targets = load_coverage_targets()
    if served and repo["kind"] != "apps":
        coverage = coverage_plan(served[0][0], repo["kind"], confirmed_answers(profile), targets)
        repo_values = {**pack_values(served[0][0]), **coverage_values(served[0][0], coverage)}
        if not coverage and coverage_wanted(repo["kind"], confirmed_answers(profile), targets):
            repo_values["pack.coverage_todo"] = "yes"
    elif served:
        answers = confirmed_answers(profile)
        parts_text = (f"{p.rstrip('/')} ({part_stack(repo, profile, p.split('/')[1])})" for _, p in served)
        repo_values = {"pack.parts": ", ".join(parts_text)}
        if any(coverage_wanted(p.split("/")[1], answers, targets) for _, p in served):
            repo_values["pack.coverage_todo"] = "yes"
    answers_ = confirmed_answers(profile)
    # a web or mobile repo of a multi-repo project uses the API, not the database, mail or S3 (#102)
    services = [] if repo["kind"] in ("web", "mobile") else run_local.services_for(answers_, run_local.load_services())
    # a mobile app (a pack without `health`) is not a server: a repo of only mobile apps gets no Compose file
    # nor does a repo whose apps run on this machine and that has no service of its own (#145)
    compose = run_local.compose_wanted(served, answers_, services)
    slug = str((profile.get("project") or {}).get("slug") or "app")
    others = [r for r in profile.get("repos", []) if r.get("name") != repo.get("name")]
    compose_text = run_local.compose_file(repo, served, answers_, slug, services, others) if compose else ""
    if served:
        ports = run_local.host_ports(compose_text)
        local = {
            "pack.run_steps": run_local.run_steps(repo, parts, served, answers_, services, bool(compose), others),
            "pack.docker_doc": run_local.docker_doc(answers_, services, served, bool(compose), ports),  # #99, #147
        }
        if repo["kind"] == "apps":
            local["pack.apps_phony"], local["pack.apps_setup"], local["pack.apps_make"] = run_local.apps_make(served, answers_)
            local["pack.apps_seed"] = "yes" if any(p["commands"].get("seed") for p, _ in served) else ""
            local.update(apps_ci_values(served, profile, templates, answers_))
            local.update(run_local.apps_hooks(served))
        local["pack.compose_phony"], local["pack.compose_make"] = run_local.compose_make(answers_, services, served, bool(compose))
        repo_values = {**(repo_values or {}), **{k: v for k, v in local.items() if v}}
    if contract := api_contract(repo, profile, packs or {}):  # #166
        repo_values = {**(repo_values or {}), **contract}
    if absent := missing_parts(repo, profile, parts, served):
        repo_values = {**(repo_values or {}), "pack.missing_parts": absent}
    if (platforms := platform_apps(profile)) and platform_host(profile) == repo["name"]:
        repo_values = {**(repo_values or {}), "pack.platform_apps": ", ".join(platforms)}
    if deploy := deploy_values(repo, served, answers_):  # ADR 0026: deploy, rollback and release workflows
        repo_values = {**(repo_values or {}), **deploy}
    infra_files, infra_values, infra_tools = infra_starter(repo, profile, templates, packs or {})
    if any(kind == "infra" and prefix in {p for _, p in served} for kind, prefix in parts):
        infra_values.pop("pack.infra_todo", None)  # a pack made for this project serves it
    if infra_values:
        repo_values = {**(repo_values or {}), **infra_values}
    folders = [(base, prefix, templates, "", repo_values) for base, prefix in folders]
    # A pack's files are our layer too, so they share the collision check below: the same path from a pack and
    # from a template is a bug in one of the two, and neither may silently win.
    own = {p["id"]: repo_values for p, _ in served[:1]} if coverage else {}  # a pack's files see the repo's gate
    folders += [
        (p.folder / "files", prefix, p.folder, f"stack-packs/{p['id']}/", own.get(p["id"]) or pack_values(p)) for p, prefix in served
    ]
    held_packs = {}  # files folder -> (pack, files we already wrote), for the template packs that must not write their starter
    for p, prefix in served if repo_dir is not None else []:
        if p["create"]["kind"] != "template":
            continue
        hold = holds_back(repo_dir, prefix, p)
        if hold:
            held_packs[p.folder / "files"] = (p, written(repo_dir, prefix))
        if starters is not None:
            starters.setdefault(prefix, {})[p["id"]] = HELD if hold else WRITTEN
    held = []
    for base, prefix, top, label, values in folders:
        if not base.is_dir():
            continue
        for rel, f in _tree(base, prefix):
            if base in held_packs:
                pack, ours = held_packs[base]
                name = rel[len(prefix) :]
                if name not in ours and is_starter(pack, name):  # someone's app
                    held.append(rel)
                    continue
            if rel in sources:
                raise GenerateError(f"{repo['name']}: two templates produce {rel}: {sources[rel][0]} and {f}")
            sources[rel] = (f, label + f.relative_to(top).as_posix(), values)
    files, skipped = {}, []
    for rel, (f, name, values) in sources.items():
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            raise GenerateError(f"{f}: templates must be UTF-8 text ({e})") from e
        out = render(text, profile, name=name, repo=repo, pack_values=values)
        check_slots(out, name)
        if not out.strip() and text.strip():  # an empty template (`.gitkeep`) is meant to be an empty file
            skipped.append(rel)
        else:  # fixed modes, never the checkout's: a script (shebang) is executable, the rest is not
            files[rel] = (normalize(out), 0o755 if out.startswith("#!") else 0o644)
    add_answer_blocks(files, repo, served, profile, packs or {})
    for rel in infra_files:
        if rel in files:
            raise GenerateError(f"{repo['name']}: a template and the infrastructure starter both produce {rel}")
    files.update(infra_files)
    if repo["kind"] == "apps" and ".gitignore" not in files:
        files[".gitignore"] = (APPS_GITIGNORE, 0o644)  # the root of several apps; each app has its own as well
    if compose:
        if COMPOSE_FILE in files:
            raise GenerateError(f"{repo['name']}: a template and the Compose generator both produce {COMPOSE_FILE}")
        files[COMPOSE_FILE] = (compose_text, 0o644)
    agent_files, agent_skipped, kinds = agents
    # a multi-repo project: the web repo gets no db-reviewer, the API repo no frontend-builder (#102)
    agent_files = {rel: v for rel, v in agent_files.items() if repo["kind"] in kinds.get(rel, (repo["kind"],))}
    for rel in agent_files:
        if rel in files:
            raise GenerateError(f"{repo['name']}: a template and the agent catalog both produce {rel}")
    files.update(agent_files)
    # One list of the programs this repo needs, for `make setup` and for doctor (#48, #56).
    tools = repo_tools.tools_for(served, {**confirmed_answers(profile), **infra_tools}, coverage=coverage is not None)
    check = repo_tools.check_script(tools, mise=_uses_mise(profile))
    ours = [(TOOLS_JSON, repo_tools.tools_json(tools), 0o644), (CHECK_TOOLS, check, 0o755)]
    # One setup command on every system, in every repo: ./setup or .\setup.cmd (ADR 0027, #84); `make setup` runs it.
    slug = str((profile.get("project") or {}).get("slug") or "app")
    ours += setup_files.files(slug, served, confirmed_answers(profile), tools, coverage=coverage is not None)
    if coverage:
        ours += [
            (COVERAGE_JSON, json.dumps(coverage, indent=2) + "\n", 0o644),
            (CHECK_COVERAGE, CHECK_COVERAGE_SOURCE.read_text(encoding="utf-8"), 0o755),
        ]
    for rel, content, mode in ours:
        if rel in files:
            raise GenerateError(f"{repo['name']}: a template produces {rel}, which generate.py writes")
        files[rel] = (content, mode)
    files["project-profile.yaml"] = (PROFILE_HEADER + profile_text, 0o644)
    # The licence texts of the files this repo got from other projects travel with it (#114, ADR 0045).
    sourced = {rel: label for rel, (_, label, _) in sources.items() if rel in files and label.startswith("stack-packs/")}
    sourced |= {rel: setup_files.LAUNCHER_SOURCE[rel] for rel in files if rel in setup_files.LAUNCHER_SOURCE}
    if (text := notices.render(sourced)) is not None:
        if notices.FILE in files:
            raise GenerateError(f"{repo['name']}: a template produces {notices.FILE}, which generate.py writes")
        files[notices.FILE] = (text, 0o644)
    return files, skipped + held + agent_skipped


def infra_starter(repo: dict, profile: dict, templates: Path, packs: dict) -> tuple[dict, dict, dict]:
    """The Terraform / OpenTofu starter of a repo that holds the infrastructure (infra.py, ADR 0025): its files,
    the `pack.*` values the shared templates see (Makefile targets, README section), and the values the tool list
    is evaluated with. Nothing when the templates folder has no `infra/` (a test's) or the repo holds no infra.
    The apps it runs are the ones the deploy workflows deploy (deploy.py): each backend and web part of the
    project's repos, with its pack's port and health path."""
    if not (templates / "infra").is_dir():
        return {}, {}, {}
    apps, app_packs = {}, {}
    for other in profile.get("repos") or []:
        for pack, prefix in packs_of(other, profile, packs) if isinstance(other, dict) else []:
            kind = prefix.split("/")[1] if prefix else other.get("kind")
            if kind in ("backend", "web") and kind not in apps:
                health = pack.get("health") or {}
                apps[kind] = {"port": int(health.get("port") or 8000), "health_path": health.get("path") or "/"}
                app_packs[kind] = pack.get("id")
    for kind, env in infra.server_env(apps, app_packs, confirmed_answers(profile)).items():
        apps[kind]["env"] = env
    try:
        return infra.plan(repo, profile, templates, apps=apps)
    except (OSError, KeyError) as e:
        raise GenerateError(f"{repo['name']}: the infrastructure starter: {e}") from e


def tool_answers(repo: dict, profile: dict, root: Path, packs: dict) -> dict:
    """The values a repo's program list (repo_tools.tools_for) is worked out with: the confirmed answers, plus the
    infrastructure starter's (the Terraform engine and whether this repo holds it). generate, install and doctor
    all call this, so they list the same programs."""
    _, _, infra_tools = infra_starter(repo, profile, root / "templates", packs)
    return {**confirmed_answers(profile), **infra_tools}


CI_APP_SETUP = "partials/ci-app-setup.yml.tmpl"  # one app's toolchain and install steps in CI, for an apps repo


def only_when_created(steps: str, pack: dict, prefix: str) -> str:
    """An app's CI steps, run only once its generator has created the app: until then one step warns and says what to
    do, and the other apps' checks still run (#122)."""
    absent = run_local.unfinished(pack, prefix)
    if not absent or not steps:
        return steps
    found = f"hashFiles('{prefix}{absent[0]}')"
    steps = re.sub(r"(?m)^(      - .*)$", lambda m: f"{m.group(1)}\n        if: ${{{{ {found} != '' }}}}", steps)
    return (
        f"{steps}\n      - name: {prefix.rstrip('/')} is not created yet\n        if: ${{{{ {found} == '' }}}}\n        run: |\n"
        f'          echo "::warning title={prefix.rstrip("/")} is not created yet::{absent[1]}"'
    )


def apps_ci_values(served: list[tuple[dict, str]], profile: dict, templates: Path, answers: dict) -> dict[str, str]:
    """An apps repo's CI: the setup steps of every app (one toolchain each), and which repo-wide make targets exist,
    so ci.yml and e2e.yml run the same `make` targets as a developer."""
    if not (templates / CI_APP_SETUP).is_file():  # a templates folder without it (a test's) gets no CI steps
        return {}
    text = (templates / CI_APP_SETUP).read_text(encoding="utf-8")
    steps = [
        only_when_created(
            render(text, profile, name=CI_APP_SETUP, pack_values={**pack_values(p), "pack.dir": prefix.rstrip("/")}).rstrip("\n"), p, prefix
        )
        for p, prefix in served
    ]
    out = {"pack.apps_ci_setup": "\n".join(s for s in steps if s)}
    for target in ("lint", "format", "typecheck", "build", "test", "e2e"):
        out[f"pack.apps_{target}"] = "yes" if any(p["commands"].get(target) for p, _ in served) else ""
    web = [(p, prefix) for p, prefix in served if prefix == "apps/web/"]
    if web and web[0][0]["commands"].get("e2e"):
        p, prefix = web[0]
        browser = (
            "\n      - name: Install the browser\n"
            f"        working-directory: {prefix.rstrip('/')}\n"
            "        run: |\n          pnpm exec playwright install --with-deps --only-shell chromium"
        )
        setup = render(text, profile, name=CI_APP_SETUP, pack_values={**pack_values(p), "pack.dir": prefix.rstrip("/")}).rstrip("\n")
        out["pack.apps_e2e_setup"] = only_when_created(setup + browser, p, prefix)
    if str((answers.get("F11") or {}).get("value") or "").startswith("Dockerfile per app"):
        lines = []
        for p, prefix in ((p, prefix) for p, prefix in served if p.get("health")):  # only servers get an image
            build = f"docker build {prefix.rstrip('/')}"
            if absent := run_local.unfinished(p, prefix):
                build = f'if [ -f {prefix}{absent[0]} ]; then {build}; else echo "{absent[1]}"; fi'
            lines.append("          " + build)
        out["pack.apps_docker"] = "\n".join(lines)
    return out


def add_answer_blocks(files: dict, repo: dict, served: list[tuple[dict, str]], profile: dict, packs: dict) -> None:
    """Adds, to each pack's `.env.example` in `files`, the variables the answers imply (env_example.py, ADR 0016)."""
    answers = confirmed_answers(profile)
    slug = str((profile.get("project") or {}).get("slug") or "app")
    fields = {"slug": slug, "db": env_example.db_name(slug)}
    value = lambda qid: (answers.get(qid) or {}).get("value")  # noqa: E731
    if (api := pack_for(value("D2"), packs, answers)) is not None:
        fields["api_port"] = str(api["health"]["port"])
    if value("C1") == "Yes" and (web := pack_for(value("C2"), packs, answers)) is not None:
        fields["web_port"] = str(web["health"]["port"])
    groups = None
    for pack, prefix in served:
        rel = prefix + ".env.example"
        if rel not in files:
            continue
        groups = groups if groups is not None else env_example.load_groups()
        kind = prefix.split("/")[1] if prefix else repo["kind"]  # an apps repo's parts are in apps/<kind>/
        text, mode = files[rel]
        files[rel] = (normalize(text + env_example.answer_block(text, kind, pack, answers, fields, groups)), mode)


# ---- agents -----------------------------------------------------------------------------------------------

AGENTS_DIR = ".claude/agents/"
TOOL_NAMES = {  # catalog wording -> tool names a subagent's `tools:` line accepts
    "Browser (Claude in Chrome / Playwright)": ["Read", "mcp__claude-in-chrome__*", "mcp__playwright__*"],
}
SINGLE_MODEL = "Single model"  # the J6 option that drops the model line (compared as a prefix, like ADR 0007)


def agent_tools(text: str) -> str:
    """The catalog's human `tools` wording as a `tools:` line: `A, B + x` -> `A, B, <x's tool names>`."""
    names = []
    for part in re.split(r"\s*\+\s*", text.strip()):
        names += TOOL_NAMES.get(part, [t.strip() for t in part.split(",") if t.strip()])
    return ", ".join(dict.fromkeys(names))


def agent_file(agent: dict, single_model: bool) -> str:
    description = f"{agent['role'].rstrip('.')}. Use {agent['trigger']}."
    lines = [
        "---",
        f"name: {agent['name']}",
        f"description: {json.dumps(description, ensure_ascii=False)}",
        f"tools: {agent_tools(agent['tools'])}",
    ]
    if not single_model:
        lines.append(f"model: {agent['model']}")
    lines += [
        "---",
        "",
        f"You are the {agent['name']} agent. Your job: {agent['role'][:1].lower() + agent['role'][1:].rstrip('.')}.",
        "",
        "Read `CLAUDE.md` first: it holds this project's rules, and the `project-conventions` skill holds this repo's stack,",
        "folder rules, commands and naming. Follow both; report anything that contradicts them instead of working around it.",
        "",
    ]
    if agent.get("checks"):  # what the agent does each time, so its prompt is more than its one-line role (#97)
        lines += ["Each time:", ""] + [f"{i}. {c}" for i, c in enumerate(agent["checks"], 1)] + [""]
    return "\n".join(lines)


def agent_repo_kinds(entries: list[dict]) -> dict[str, tuple[str, ...]]:
    """{agent relpath: the repo kinds it is written to}, for the catalog entries that have `repos`; the others go to
    every repo. An apps repo (monorepo) holds every part, so it always gets them."""
    return {f"{AGENTS_DIR}{a['name']}.md": (*a["repos"], "apps") for a in entries if a.get("repos")}


def plan_agents(profile: dict, catalog_path: Path) -> tuple[dict, list[str], dict[str, tuple[str, ...]]]:
    """({relpath: (content, mode)}, skipped relpaths, {relpath: repo kinds}) for the agents chosen in J3, all from
    one read of the catalog. No catalog file means no agents."""
    if not catalog_path.is_file():
        return {}, [], {}
    answers = confirmed_answers(profile)
    chosen = (answers.get("J3") or {}).get("value") or []
    chosen = chosen if isinstance(chosen, list) else [chosen]
    entries = (load_yaml_file(catalog_path) or {}).get("agents", [])
    catalog = {a["name"]: a for a in entries}
    other = [str(n) for n in chosen if str(n).strip().lower() == "other"]  # a typed-in agent: nothing to generate from
    chosen = [n for n in chosen if str(n).strip().lower() != "other"]
    unknown = [n for n in chosen if n not in catalog]
    if unknown:
        raise GenerateError([f"J3: {n!r} is not an agent in {catalog_path.name}" for n in unknown])
    single = evaluate(f"J6 = {SINGLE_MODEL}", answers)
    typed = (answers.get("J3") or {}).get("other")
    files, skipped = (
        {},
        [f"J3: {o}" + (f" ({typed})" if typed else "") + " has no catalog entry; add it with buildstrata:new-agent" for o in other],
    )
    for name in chosen:
        rel = f"{AGENTS_DIR}{name}.md"
        try:
            holds = evaluate(catalog[name].get("generate_if", "never"), answers)
        except ValueError as e:
            raise GenerateError(f"{catalog_path.name}: {name}: generate_if: {e}") from e
        if holds:
            files[rel] = (agent_file(catalog[name], single), 0o644)
        else:
            skipped.append(rel)
    return files, skipped, agent_repo_kinds(entries)


# ---- writing ----------------------------------------------------------------------------------------------


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def _write(path: Path, data, mode: int) -> None:
    """Write beside the target and `os.replace`, never through a symlink."""
    if path.is_symlink():
        raise GenerateError(f"{path}: is a symlink; refusing to write through it")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".buildstrata-tmp")  # O_EXCL: never follows a link
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)
            if hasattr(os, "fchmod"):  # Windows has no fchmod, and no executable bit to keep
                os.fchmod(f.fileno(), mode)
        os.replace(name, path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def requirement_files(
    requirements: Path, dest: str = "docs/requirements/", leave_out: tuple[str, ...] = ()
) -> tuple[list[tuple[str, Path]], list[str]]:
    """(relpath in the repo, source) for each regular file under requirements, and the files skipped.
    `leave_out`: top-level folders not copied (each repo writes its own `docs/estimation/actuals/`)."""
    found, skipped = [], []
    if not requirements.is_dir():
        return found, skipped
    base = requirements.resolve()
    for src in sorted(requirements.rglob("*")):
        inside = src.relative_to(requirements)
        if inside.parts and inside.parts[0] in leave_out:
            continue
        rel = dest + inside.as_posix()
        if dest == REQUIREMENTS_DEST and inside.parts and inside.parts[0] != "source":
            # the documents the project started from: in a repo they are kept apart, in docs/requirements/source/
            rel = REQUIREMENTS_DEST + "source/" + inside.as_posix()
        if src.is_symlink():
            skipped.append(rel)
        elif src.is_file():
            if base in src.resolve().parents:
                found.append((rel, src))
            else:
                skipped.append(rel)
    return found, skipped


def adr_files(adr_dir: Path) -> tuple[list[tuple[str, Path]], list[str]]:
    """(relpath in the repo, source) for each regular `*.md` directly in the workspace's docs/adr, and the links skipped."""
    found, skipped = [], []
    if not adr_dir.is_dir():
        return found, skipped
    for src in sorted(adr_dir.glob("*.md")):
        rel = "docs/adr/" + src.name
        if src.is_file() and not src.is_symlink():
            found.append((rel, src))
        else:
            skipped.append(rel)
    return found, skipped


def preflight(out: Path, repo_dir: Path, rels: list[str]) -> list[str]:
    """Problems that would stop or misdirect a write into this repo, found before anything is written."""
    problems = []
    cur = out
    for part in repo_dir.relative_to(out).parts:
        cur = cur / part
        if cur.is_symlink():
            return [f"{cur}: is a symlink; repos must be real folders inside the output folder"]
    if out.resolve() not in repo_dir.resolve().parents:
        return [f"{repo_dir}: resolves outside the output folder"]
    if repo_dir.exists() and not repo_dir.is_dir():
        return [f"{repo_dir}: is a file where the repo's folder is needed; move it, then re-run"]
    for rel in [*rels, MANIFEST]:
        if any(p.rstrip(" .").casefold() in UNSAFE_PARTS for p in rel.split("/")):
            problems.append(f"{repo_dir / rel}: is inside git's own folder; refusing to write there")
            continue
        for suffix in ("", ".buildstrata-new"):
            cur = repo_dir
            parts = (rel + suffix).split("/")
            for i, part in enumerate(parts):
                cur = cur / part
                if cur.is_symlink():
                    problems.append(f"{cur}: is a symlink; refusing to write through it")
                    break
                if i < len(parts) - 1 and cur.exists() and not cur.is_dir():
                    problems.append(f"{cur}: is a file where a folder is needed")
                    break
                if i == len(parts) - 1 and cur.is_dir():
                    problems.append(f"{cur}: is a folder where a file is needed; move it, then re-run")
        dest = repo_dir / rel
        if dest.is_file() and not dest.is_symlink():
            try:
                _read(dest)
            except UnicodeDecodeError:
                problems.append(f"{dest}: is not UTF-8 text; fix or remove it, then re-run")
    manifest = repo_dir / MANIFEST
    if manifest.is_symlink():
        problems.append(f"{manifest}: is a symlink; refusing to write through it")
    elif manifest.is_file():
        try:
            data = json.loads(_read(manifest))
            if not isinstance(data.get("files"), dict):
                raise ValueError("no `files` mapping")
            starters = data.get("starters", {})
            if not isinstance(starters, dict) or not all(
                isinstance(part, dict) and all(v in (WRITTEN, HELD) for v in part.values()) for part in starters.values()
            ):
                raise ValueError(f'`starters` must map each part to {{pack id: "{WRITTEN}" or "{HELD}"}}')
        except (ValueError, AttributeError) as e:
            problems.append(f"{manifest}: is not a valid manifest ({e}); fix or remove it, then re-run")
    return problems


def git_init(repo_dir: Path) -> None:
    # main: the workflows' push triggers name it (a trigger cannot read the default branch), so a person whose git
    # starts repos on another branch would get workflows that never run (#92). HEAD is pointed at it after `git init`,
    # which every git does; `git init -b` needs 2.28. `--` and an absolute path: a path is never read as an option.
    try:
        path = str(repo_dir.resolve())
        subprocess.run(["git", "init", "-q", "--", path], check=True, capture_output=True, text=True)
        subprocess.run(["git", "-C", path, "symbolic-ref", "HEAD", "refs/heads/main"], check=True, capture_output=True, text=True)
    except FileNotFoundError as e:
        raise GenerateError("git is not installed or not on PATH") from e
    except subprocess.CalledProcessError as e:
        raise GenerateError(f"git init failed in {repo_dir}: {e.stderr.strip()}") from e


def write_repo(
    repo: dict,
    repo_dir: Path,
    files: dict,
    skipped: list[str],
    req_files: list,
    req_skipped: list,
    starters: dict,
    dry_run: bool = False,
) -> tuple[dict, list]:
    """Write one repo and report what changed; with dry_run, report the same and write nothing."""
    existed = (repo_dir / ".git").exists()

    def write(path: Path, data, mode: int) -> None:
        if not dry_run:
            _write(path, data, mode)

    if not dry_run:
        repo_dir.mkdir(parents=True, exist_ok=True)
        if not existed:
            git_init(repo_dir)

    manifest_path = repo_dir / MANIFEST
    first_run = not manifest_path.exists()
    previous = json.loads(_read(manifest_path)) if not first_run else {}
    old = previous.get("files", {})
    records = previous.get("starters", {})
    for prefix, part in starters.items():
        records[prefix] = part | records.get(prefix, {})  # the first decision stands
    report = {
        "name": repo["name"],
        "path": repo["path"],
        "existed": existed,
        "written": [],
        "kept": [],
        "new": [],
        "skipped": list(skipped),
        "stale": [],
    } | (
        {"unchanged": [], "held": sorted(f"{prefix}{pack}" for prefix, part in records.items() for pack, v in part.items() if v == HELD)}
        if dry_run
        else {}
    )
    prose, manifest = [], {}

    for rel in sorted(files):
        content, mode = files[rel]
        dest = repo_dir / rel
        stale = dest.with_name(dest.name + ".buildstrata-new")
        if dest.exists():
            current = _read(dest)
            same = (content.encode("utf-8") if isinstance(content, str) else content) == dest.read_bytes()
            if same and (rel not in old or digest(current) != old[rel]):
                # #165: the file already holds what we would write: no copy to compare, and none to commit
                if stale.exists() and not dry_run:
                    stale.unlink()
                # it holds our bytes, so record them as ours: an old or missing digest would make the next
                # template change look like a person's edit and leave a copy instead of an update
                manifest[rel] = digest(current)
                continue
            if rel not in old or digest(current) != old[rel]:
                # a person owns this file now: leave it, offer the new version beside it
                write(stale, content, mode)
                report["kept"].append(rel)
                report["new"].append(rel + ".buildstrata-new")
                if rel in old:
                    manifest[rel] = old[rel]
                continue
            content = carry_prose(content, current)
            if dry_run and (content.encode("utf-8") if isinstance(content, str) else content) == dest.read_bytes():
                report["unchanged"].append(rel)  # rendered again to the same bytes: nothing to show as updated
        if stale.exists() and not dry_run:
            stale.unlink()
        write(dest, content, mode)
        manifest[rel] = digest(content)
        report["written"].append(rel)
        prose += [{"repo": repo["name"], "file": rel, "slot": s, "brief": b} for s, b in empty_slots(content)]

    for rel in sorted(old):
        if rel not in files and (repo_dir / rel).is_file():
            # the new answers no longer produce it: report it, never delete it, and keep reporting until it is gone
            report["stale"].append(rel)
            manifest[rel] = old[rel]

    if first_run:
        report["skipped"] = skipped + req_skipped
        for rel, src in req_files:
            if not (repo_dir / rel).exists():
                write(repo_dir / rel, src.read_bytes(), 0o644)
                report["written"].append(rel)

    # `repo` tells the installer which parts this repo holds (ADR 0014), even after the folder is renamed.
    data = {"files": manifest, "repo": {"kind": repo["kind"], "path": repo["path"]}} | ({"starters": records} if records else {})
    write(manifest_path, json.dumps(data, indent=2, sort_keys=True) + "\n", 0o644)
    return report, prose


# where `drop_same_copies` never looks: dependencies and build output, which hold no copy of ours
NOT_OURS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "deps",
    "_build",
    "target",
    "build",
    "dist",
    ".gradle",
    "Pods",
    ".dart_tool",
    "vendor",
    ".next",
    ".nuxt",
    ".svelte-kit",
    "coverage",
}


def drop_same_copies(folder: Path) -> list[str]:
    """Delete each `<file>.buildstrata-new` that is byte for byte the same as `<file>` beside it, as a formatter or an
    app's own generator can make it (#165); return their paths relative to `folder`. A copy that differs is the
    person's to merge and is never touched."""
    gone = []
    for top, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in NOT_OURS)
        for name in sorted(n for n in names if n.endswith(".buildstrata-new")):
            copy = Path(top) / name
            original = copy.with_name(name[: -len(".buildstrata-new")])
            if copy.is_symlink() or original.is_symlink() or not original.is_file():
                continue
            if copy.read_bytes() == original.read_bytes():
                copy.unlink()
                gone.append(copy.relative_to(folder).as_posix())
    return gone


def update_gitignore(out: Path, repos: list[dict], dry_run: bool = False) -> list[str]:
    """Add each repo folder to the output folder's .gitignore; return the lines added (or that would be)."""
    path = out / ".gitignore"
    existing = _read(path) if path.exists() else ""
    have = {line.strip() for line in existing.splitlines()}
    missing = []
    for repo in repos:
        line = "/" + repo["path"] + "/"
        if line not in have and line not in missing:
            missing.append(line)
    if missing and not dry_run:
        sep = "" if not existing or existing.endswith("\n") else "\n"
        _write(path, existing + sep + "\n".join(missing) + "\n", 0o644)
    return missing


def generate(profile_path, out, root=DEFAULT_ROOT, templates=None, dry_run: bool = False) -> dict:
    profile_path, out, root = Path(profile_path), Path(out), Path(root)
    templates = Path(templates) if templates else root / "templates"
    profile = load_yaml_file(profile_path)
    problems = validate(profile, root, draft_ok=dry_run)
    if problems:
        raise GenerateError(problems)

    profile_text = _read(profile_path)
    workspace = profile_path.resolve().parent
    requirements = workspace / "docs" / "requirements"
    estimation = workspace / "docs" / "estimation"
    adr_dir = workspace / "docs" / "adr"
    ws_problems = [
        f"{d}: is a symlink; the workspace requirements, estimate and ADRs must be real folders"
        for d in (workspace / "docs", requirements, estimation, adr_dir)
        if d.is_symlink()
    ]
    for d in (requirements, estimation, adr_dir):
        if d.exists() and d.resolve() != d:
            ws_problems.append(f"{d}: resolves elsewhere ({d.resolve()}); refusing to copy it")
    if ws_problems:
        raise GenerateError(ws_problems)
    adrs, adr_skipped = adr_files(adr_dir)
    # the architect's write-up (buildstrata:architect), which the stack ADR points to
    arch = [("docs/" + f.name, f) for f in sorted((workspace / "docs").glob("architecture*.md")) if f.is_file() and not f.is_symlink()]
    adrs = adrs + arch
    # Render everything first, so a bad template stops the run before any repo is touched.
    agents = plan_agents(profile, templates.parent / "agents" / "catalog.yaml")
    packs = load_stack_packs(root, workspace)
    if problems := container_problems(profile, packs):
        raise GenerateError(problems)
    plans = []
    for repo in profile["repos"]:
        starters = {}
        files, skipped = plan_repo(
            repo,
            profile,
            templates,
            profile_text,
            skeletons=not adrs,
            agents=agents,
            packs=packs,
            repo_dir=out / repo["path"],
            starters=starters,
        )
        plans.append((repo, files, skipped, starters))

    req_files, req_skipped = requirement_files(requirements)
    # the estimate (ADR 0012) goes to every repo too; each repo logs its own hours in actuals/, so those stay behind
    est_files, est_skipped = requirement_files(estimation, "docs/estimation/", leave_out=("actuals",))
    req_files, req_skipped = (
        req_files + est_files + adrs,
        req_skipped + est_skipped + adr_skipped,
    )  # the workspace ADRs are copied once, like requirements
    problems = []
    for repo, files, *_ in plans:
        problems += preflight(out, out / repo["path"], sorted(files) + [r for r, _ in req_files])
    gi = out / ".gitignore"
    if gi.is_symlink():
        problems.append(f"{gi}: is a symlink; refusing to write through it")
    elif gi.is_file():
        try:
            _read(gi)
        except UnicodeDecodeError:
            problems.append(f"{gi}: is not UTF-8 text")
    if problems:
        raise GenerateError(problems)

    if not dry_run:
        out.mkdir(parents=True, exist_ok=True)
    added = update_gitignore(out, profile["repos"], dry_run)
    report = {"repos": [], "prose": []} | ({"dry_run": True, "gitignore": added} if dry_run else {})
    for repo, files, skipped, starters in plans:
        repo_report, prose = write_repo(repo, out / repo["path"], files, skipped, req_files, req_skipped, starters, dry_run)
        report["repos"].append(repo_report)
        report["prose"] += prose
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Generate the repos of an approved Buildstrata profile")
    ap.add_argument("--profile", required=True, help="the workspace's project-profile.yaml")
    ap.add_argument("--out", required=True, help="folder the repos are created in (normally the workspace)")
    ap.add_argument("--root", default=str(DEFAULT_ROOT), help="plugin root (data/, defaults/, templates/, stack-packs/)")
    ap.add_argument("--dry-run", action="store_true", help="report what would be written and write nothing; a ready draft is enough")
    args = ap.parse_args(argv)
    try:
        report = generate(args.profile, args.out, args.root, dry_run=args.dry_run)
    except GenerateError as e:
        for p in e.problems:
            print(p, file=sys.stderr)
        return 1
    except (RenderError, yaml.YAMLError, OSError, ValueError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
