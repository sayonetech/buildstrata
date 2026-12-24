#!/usr/bin/env python3
"""Generate the repos of an approved project profile.

    generate.py --profile project-profile.yaml --out DIR [--root PLUGIN_ROOT]

For each entry of `repos` in the profile: create the folder (`git init` when it is not a repo yet),
render the templates, copy the profile and the workspace requirements, write `.buildstrata/manifest.json`.
Prints a JSON report; exits 1 with the problems on stderr when the profile is not ready.

Template layout under `templates/`:
    common/**              into every repo
    kind/<kind>/**         into the repo root, or into `apps/<kind>/` of a `kind: apps` repo (one per part)
    a file name ending in `.tmpl` loses the suffix; a file that renders empty is skipped.

Prose slots: `<!-- buildstrata:prose <slot>: <brief> -->` body `<!-- /buildstrata:prose -->`. Generation writes
the body empty; Claude fills it later and a re-run keeps the filled body. The manifest hash of a file is the
SHA-256 of `normalize(text)`, so filling a slot is not a human edit.

Re-runs, per file: unchanged since the manifest -> render again (filled prose carried over by slot name);
changed by a person -> leave it and write `<file>.buildstrata-new` beside it; missing -> render it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import yaml  # noqa: E402
from questionnaire import check_profile, confirmed_answers, load_defaults, load_questions, load_yaml_file  # noqa: E402
from render import RenderError, render  # noqa: E402

DEFAULT_ROOT = HERE.parents[2]
KINDS = ("backend", "web", "mobile", "infra")
PROFILE_HEADER = "# Generated from the workspace copy. Change that one and re-run bootstrap.\n"
MANIFEST = ".buildstrata/manifest.json"

PROSE = re.compile(
    r"(?P<open><!-- buildstrata:prose (?P<slot>[^\s:]+): (?P<brief>[^\n]*?) -->)"
    r"(?P<body>.*?)"
    r"(?P<close><!-- /buildstrata:prose -->)",
    re.DOTALL,
)


class GenerateError(ValueError):
    """The profile or the templates cannot be generated from; `problems` lists why."""

    def __init__(self, problems):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        super().__init__("; ".join(self.problems))


def normalize(text: str) -> str:
    """The text with every prose body emptied."""
    return PROSE.sub(lambda m: m.group("open") + m.group("close"), text)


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
        if path.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", path) or ".." in norm.parts or ".git" in norm.parts:
            problems.append(f"{label}: path {path!r} is outside the output folder (absolute, `..` or `.git`)")
        elif str(norm) == ".":
            problems.append(f"{label}: path {path!r} is the output folder itself")
        else:
            seen.append((label, norm))
    for i, (a_label, a) in enumerate(seen):
        for b_label, b in seen[i + 1 :]:
            if a == b or a in b.parents or b in a.parents:
                problems.append(f"{b_label}: path {str(b)!r} overlaps the path of {a_label}")
    return problems


def validate(profile, root: Path) -> list[str]:
    if not isinstance(profile, dict) or not profile:
        return ["profile: empty or not a mapping"]
    if profile.get("status") != "approved":
        return [f"status: {profile.get('status')!r}; generation needs an approved profile (status: approved)"]
    problems = check_profile(
        load_questions(root / "data" / "questionnaire.yaml"),
        profile,
        load_defaults(root / "defaults" / "house-defaults.yaml"),
        ready=True,
    )
    if problems:
        return problems
    return repo_path_problems(profile.get("repos"))


# ---- templates --------------------------------------------------------------------------------------------


def _tree(base: Path, prefix: str):
    """Yield (destination relpath, template file) for every file under `base`."""
    for f in sorted(base.rglob("*")):
        if not f.is_file() or f.name == ".DS_Store":
            continue
        rel = f.relative_to(base).as_posix()
        if rel.endswith(".tmpl"):
            rel = rel[: -len(".tmpl")]
        yield prefix + rel, f


def parts_of(repo: dict, profile: dict) -> list[tuple[str, str]]:
    """(kind, destination prefix) for each set of kind templates this repo takes."""
    if repo["kind"] != "apps":
        return [(repo["kind"], "")]
    answers = confirmed_answers(profile)
    gate = lambda qid: (answers.get(qid) or {}).get("value") == "Yes"  # noqa: E731
    kinds = ["backend"] + (["web"] if gate("C1") else []) + (["mobile"] if gate("E1") else [])
    return [(k, f"apps/{k}/") for k in kinds]


def plan_repo(repo: dict, profile: dict, templates: Path, profile_text: str) -> tuple[dict, list[str]]:
    """{relpath: (content, mode)} for one repo and the relpaths that rendered empty. Writes nothing."""
    sources: dict[str, Path] = {}
    folders = [(templates / "common", "")] + [(templates / "kind" / k, prefix) for k, prefix in parts_of(repo, profile)]
    for base, prefix in folders:
        if not base.is_dir():
            continue
        for rel, f in _tree(base, prefix):
            if rel in sources:
                raise GenerateError(f"{repo['name']}: two templates produce {rel}: {sources[rel]} and {f}")
            sources[rel] = f
    files, skipped = {}, []
    for rel, f in sources.items():
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            raise GenerateError(f"{f}: templates must be UTF-8 text ({e})") from e
        out = render(text, profile, name=f.relative_to(templates).as_posix())
        if not out.strip():
            skipped.append(rel)
        else:
            files[rel] = (normalize(out), stat.S_IMODE(f.stat().st_mode))
    files["project-profile.yaml"] = (PROFILE_HEADER + profile_text, 0o644)
    return files, skipped


# ---- writing ----------------------------------------------------------------------------------------------


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def _write(path: Path, text: str, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    os.chmod(path, mode)


def git_init(repo_dir: Path) -> None:
    try:
        subprocess.run(["git", "init", "-q", str(repo_dir)], check=True, capture_output=True, text=True)
    except FileNotFoundError as e:
        raise GenerateError("git is not installed or not on PATH") from e
    except subprocess.CalledProcessError as e:
        raise GenerateError(f"git init failed in {repo_dir}: {e.stderr.strip()}") from e


def write_repo(repo: dict, repo_dir: Path, files: dict, skipped: list[str], requirements: Path) -> tuple[dict, list]:
    existed = (repo_dir / ".git").exists()
    repo_dir.mkdir(parents=True, exist_ok=True)
    if not existed:
        git_init(repo_dir)

    manifest_path = repo_dir / MANIFEST
    first_run = not manifest_path.exists()
    old = json.loads(_read(manifest_path)).get("files", {}) if not first_run else {}
    report = {"name": repo["name"], "path": repo["path"], "existed": existed, "written": [], "kept": [], "new": [], "skipped": skipped}
    prose, manifest = [], {}

    for rel in sorted(files):
        content, mode = files[rel]
        dest = repo_dir / rel
        stale = dest.with_name(dest.name + ".buildstrata-new")
        if dest.exists():
            current = _read(dest)
            if rel not in old or digest(current) != old[rel]:
                # a person owns this file now: leave it, offer the new version beside it
                _write(stale, content, mode)
                report["kept"].append(rel)
                report["new"].append(rel + ".buildstrata-new")
                if rel in old:
                    manifest[rel] = old[rel]
                continue
            content = carry_prose(content, current)
        if stale.exists():
            stale.unlink()
        _write(dest, content, mode)
        manifest[rel] = digest(content)
        report["written"].append(rel)
        prose += [{"repo": repo["name"], "file": rel, "slot": s, "brief": b} for s, b in empty_slots(content)]

    if first_run and requirements.is_dir():
        for src in sorted(p for p in requirements.rglob("*") if p.is_file()):
            rel = "docs/requirements/" + src.relative_to(requirements).as_posix()
            if not (repo_dir / rel).exists():
                (repo_dir / rel).parent.mkdir(parents=True, exist_ok=True)
                (repo_dir / rel).write_bytes(src.read_bytes())
                report["written"].append(rel)

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_bytes((json.dumps({"files": manifest}, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return report, prose


def update_gitignore(out: Path, repos: list[dict]) -> None:
    path = out / ".gitignore"
    existing = _read(path) if path.exists() else ""
    have = {line.strip() for line in existing.splitlines()}
    missing = []
    for repo in repos:
        line = "/" + PurePosixPath(os.path.normpath(repo["path"].replace("\\", "/"))).as_posix() + "/"
        if line not in have and line not in missing:
            missing.append(line)
    if missing:
        sep = "" if not existing or existing.endswith("\n") else "\n"
        path.write_bytes((existing + sep + "\n".join(missing) + "\n").encode("utf-8"))


def generate(profile_path, out, root=DEFAULT_ROOT, templates=None) -> dict:
    profile_path, out, root = Path(profile_path), Path(out), Path(root)
    templates = Path(templates) if templates else root / "templates"
    profile = load_yaml_file(profile_path)
    problems = validate(profile, root)
    if problems:
        raise GenerateError(problems)

    profile_text = _read(profile_path)
    requirements = profile_path.resolve().parent / "docs" / "requirements"
    # Render everything first, so a bad template stops the run before any repo is touched.
    plans = [(repo, *plan_repo(repo, profile, templates, profile_text)) for repo in profile["repos"]]

    out.mkdir(parents=True, exist_ok=True)
    update_gitignore(out, profile["repos"])
    report = {"repos": [], "prose": []}
    for repo, files, skipped in plans:
        repo_report, prose = write_repo(repo, out / repo["path"], files, skipped, requirements)
        report["repos"].append(repo_report)
        report["prose"] += prose
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Generate the repos of an approved Buildstrata profile")
    ap.add_argument("--profile", required=True, help="the workspace's project-profile.yaml")
    ap.add_argument("--out", required=True, help="folder the repos are created in (normally the workspace)")
    ap.add_argument("--root", default=str(DEFAULT_ROOT), help="plugin root (data/, defaults/, templates/)")
    args = ap.parse_args(argv)
    try:
        report = generate(args.profile, args.out, args.root)
    except GenerateError as e:
        for p in e.problems:
            print(p, file=sys.stderr)
        return 1
    except (RenderError, yaml.YAMLError, OSError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
