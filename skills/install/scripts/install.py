#!/usr/bin/env python3
"""Install Buildstrata's install set for the current user, without questions.

Reads the install plan (install-set.json, generated from defaults/plugins.yaml), installs every
"always" item, every item whose `when` the project's answers meet (--profile or --answers; without either,
project-profile.yaml in the current folder when there is one), and
the ids passed with --include. What is already there is brought up to date instead: marketplaces are
refreshed and installed plugins updated (`claude plugin update`), skill checkouts pulled. MCP servers
and CLIs that exist are left as they are. It carries on
past failures and ends with one report: installed, skipped, failed, and the steps only a person
can do (sign-ins, browser extensions, admin passwords).

Uses only the Python standard library and Claude Code's own CLI:
  claude plugin marketplace add <source> --scope user
  claude plugin install <plugin>@<marketplace> --scope user
  claude mcp add --scope user ...

Language and framework items (a `project` mapping in the plan, ADR 0014) are project-only: they are installed
with `--scope local`, run inside each generated repo that holds the part they serve, so they load in that repo
and nowhere else. The repos come from the profile's `repos` (run from the workspace), or the repo the profile
copy sits in (`make setup` in a repo).

Exit codes: 0 all good, 1 something failed (see report), 2 cannot run (no `claude`, bad plan).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path, PurePosixPath

DEFAULT_PLAN = Path(__file__).resolve().parent.parent / "install-set.json"
# The questionnaire's condition grammar (ADR 0007), shared so the plan and the questions read conditions alike.
sys.path.append(str(Path(__file__).resolve().parent.parent.parent / "bootstrap" / "scripts"))
import conditions  # noqa: E402

# Where installers put programs, under the home folder: repo_tools.INSTALL_DIRS, copied because that module needs
# PyYAML and this script needs only the standard library (a test keeps the two equal).
INSTALL_DIRS = [".local/bin", ".cargo/bin", ".local/share/mise/shims", ".local/share/pnpm", "Library/pnpm"]

PARTS = ("backend", "web", "mobile")
MANIFEST = Path(".buildstrata") / "manifest.json"  # written by bootstrap's generate.py into every generated repo
TIMEOUT = 600


# Child commands must never wait for a person: no stdin, and git must fail instead of asking for a password.
CHILD_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)  # POSIX; Windows has no symlink-following open to guard


def search_path() -> str:
    """This shell's PATH, then the folders installers put programs in (~/.cargo/bin, ...) that are not on it: a
    program the bootstrap's programs step installed a moment ago, such as rustup, is not on PATH until the next
    shell (#152). Looked up at each call, as those folders can appear during the run."""
    own = os.environ.get("PATH", "")
    parts = own.split(os.pathsep)
    extra = [str(d) for d in (Path.home() / rel for rel in INSTALL_DIRS) if d.is_dir() and str(d) not in parts]
    return os.pathsep.join([own, *extra]) if extra else own


def which(program: str) -> str | None:
    return shutil.which(program, path=search_path())


def run(cmd: list[str] | str, shell: bool = False, cwd: Path | None = None) -> subprocess.CompletedProcess:
    env = {**CHILD_ENV, "PATH": search_path()}
    return subprocess.run(cmd, shell=shell, capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL, env=env, cwd=cwd)


def version_tuple(text: str) -> tuple[int, ...] | None:
    """The version in `text` (up to four parts, so 2.4.0.1 reads whole); None when there is none. A `name@x.y.z`
    token wins over the first dotted number: `npm ls -g` prints its prefix path first, which under nvm, fnm or Volta
    holds the Node version."""
    found = re.search(r"@v?(\d+(?:\.\d+){1,3})", text or "") or re.search(r"(\d+(?:\.\d+){1,3})", text or "")
    return tuple(int(x) for x in found.group(1).split(".")) if found else None


def pin_status(cli: dict, output: str) -> bool | None:
    """For a CLI part with a pinned `version` (ADR 0017): True when `output` (its check's) shows that version or a newer
    one, False when an older one, None when it shows no version. True when nothing is pinned."""
    if not cli.get("version"):
        return True
    have, want = version_tuple(output), version_tuple(str(cli["version"]))
    if have is None or want is None:
        return None
    n = max(len(have), len(want))
    return have + (0,) * (n - len(have)) >= want + (0,) * (n - len(want))


def progress(state: str, key: str, detail: str = "") -> None:
    """One line per step on stderr, so a long run shows it is moving; the report stays on stdout."""
    print(f"{state}: {key}" + (f" ({detail})" if detail else ""), file=sys.stderr, flush=True)


def profile_answers(profile: dict) -> dict:
    """The profile's answers with retired option texts read as their new ones (C2 = "Vue / Nuxt" is Nuxt, ADR 0041),
    as the generator reads them."""
    from questionnaire import _answers

    return _answers(profile)


def meets(when: str, answers: dict) -> bool:
    """Whether the answers meet a plan condition, in the questionnaire's grammar (skills/bootstrap/scripts/conditions.py):
    `QID = value`, `QID != value`, `QID includes value`, `QID set`, joined by `and` / `or`. An answer matches a
    value it starts with, so option text with a bracketed example still matches. Unanswered never matches, and
    neither does a condition that does not parse."""
    try:
        return conditions.evaluate(when, answers)
    except ValueError:
        return False


def claude(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return run(["claude", *args], cwd=cwd)


def plugin_rows() -> list[dict]:
    p = claude("plugin", "list", "--json")
    if p.returncode != 0:
        return []
    try:
        rows = json.loads(p.stdout or "[]")
        return [x for x in rows if isinstance(x, dict) and x.get("id")]
    except (json.JSONDecodeError, TypeError):
        return []


def installed_plugins(rows: list[dict] | None = None) -> set[str]:
    return {x["id"] for x in (plugin_rows() if rows is None else rows) if x.get("scope", "user") == "user"}


def synced_plugins(rows: list[dict]) -> set[str]:
    """Names of the plugins synced from the person's claude.ai account and turned on (`name@synced`, #76). A
    marketplace copy of the same name would load in its place (Claude Code docs, plugins/loading, "Name conflicts"),
    so install leaves these alone rather than adding a second copy the account did not ask for."""
    return {
        x["id"].split("@")[0]
        for x in rows
        if x.get("scope") == "synced" and (x.get("enabled") is not False or x.get("requiredByOrganization"))
    }


def same_dir(a, b) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except (OSError, TypeError):
        return False


UNSAFE_PARTS = {".git", "git~1"}  # as in generate.py: `git~1` is the NTFS short name of `.git`
# Inside a repo, the folders and files written through, by what writes them. Any of them being a link could send a
# write elsewhere, so each is refused when it is one; only the paths the item's own parts write are checked.
# `claude plugin install --scope local` writes .claude/settings.local.json; .claude/settings.json is listed in case it
# reads or writes it too. A local MCP server is stored in the user's ~/.claude.json, so it writes nothing in the repo.
PLUGIN_PATHS = (".claude", ".claude/settings.local.json", ".claude/settings.json")
SKILL_PATHS = (".claude", ".claude/skills")
GIT_PATHS = (".git", ".git/info", ".git/info/exclude")  # only items that add exclude lines (plugins, skills) write here


def claude_paths(item: dict) -> tuple[str, ...]:
    """The `.claude` paths a project-only item writes through in a repo; none for an MCP-only or CLI-only item."""
    return (PLUGIN_PATHS if item.get("plugins") else ()) + (SKILL_PATHS if item.get("skills") else ())


def repo_path_problem(path) -> str:
    """Why a profile's repo path is unsafe to join onto the workspace ('' when it is fine). Same rules as
    generate.repo_path_problems: no absolute path, drive letter, `..`, `.git` or part starting with `-`."""
    if not isinstance(path, str) or not path.strip():
        return "path is missing"
    norm = PurePosixPath(os.path.normpath(path.replace("\\", "/")))
    unsafe = any(part.rstrip(" .").casefold() in UNSAFE_PARTS for part in norm.parts)
    if path.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", path) or ".." in norm.parts or unsafe:
        return f"path {path!r} is outside the workspace (absolute, `..` or `.git`)"
    if any(part.lstrip().startswith("-") for part in norm.parts):
        return f"path {path!r} has a part that starts with `-`"
    if str(norm) == ".":
        return f"path {path!r} is the workspace itself"
    return ""


def linked_part(repo: Path, rels: tuple[str, ...]) -> str:
    """The first of `rels` inside `repo` that is a symlink ('' when none is)."""
    for rel in rels:
        if (repo / rel).is_symlink():
            return rel
    return ""


def inside(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def repo_parts(kind, answers: dict) -> set[str] | None:
    """The parts (backend, web, mobile) a repo of this kind holds; None when the kind is not known. An `apps` repo
    holds the backend, plus web and mobile when C1 / E1 say so; an infra repo holds none that project items serve."""
    if kind == "apps":
        return {"backend"} | ({"web"} if meets("C1 = Yes", answers) else set()) | ({"mobile"} if meets("E1 = Yes", answers) else set())
    if kind in PARTS:
        return {kind}
    return set() if kind == "infra" else None


def project_items(plan: dict, answers: dict, include: set[int] | None = None) -> list[tuple[dict, set[str]]]:
    """Project-only items the answers switch on, each with the repo parts (backend, web, mobile) it serves."""
    out = []
    for item in plan["items"]:
        project = item.get("project")
        if not project or item.get("kind") in ("none", "builtin", "ci", "ours"):
            continue
        parts = {part for part, when in project.items() if meets(when, answers)}
        if item.get("id") in (include or set()):
            parts = set(project)
        if parts:
            out.append((item, parts))
    return out


def manifest_repo(folder: Path) -> dict:
    """The `repo` record (kind, path) generate.py writes into a repo's manifest; {} when it has none or is unreadable."""
    try:
        data = json.loads((folder / MANIFEST).read_text())
    except (OSError, ValueError):
        return {}
    rec = data.get("repo") if isinstance(data, dict) else None
    return rec if isinstance(rec, dict) else {}


def repo_targets(profile_path: Path | None, profile: dict, answers: dict) -> tuple[list[tuple[Path, set[str], str]], list[tuple[str, str]]]:
    """(targets, rejected). Targets are (repo folder, the parts it holds, its label in the report: the path from the
    workspace, so `a/api` and `b/api` stay apart) for every generated repo this run can reach;
    rejected are ("failed" or "manual", reason) for each repo not used, so none is dropped silently.

    A profile beside `.buildstrata/manifest.json` is a repo's own copy (`make setup`): that repo only. Otherwise the
    profile is the workspace's, and its `repos` paths are relative to it: each must be a safe relative path, resolve
    inside the workspace and hold `.buildstrata/manifest.json` (it was generated).

    The parts a repo holds come from its manifest's `repo.kind`, which generate.py records, or else, in a workspace,
    from the profile entry for that exact path. A folder name is never used to guess: a repo whose kind cannot be
    told gets no parts and goes on the manual list. An `apps` repo holds the backend, plus web and mobile when C1 / E1
    say so; an infra repo holds no part that project-only items serve."""
    if profile_path is None:
        return [], []
    here = profile_path.resolve().parent
    repos = [r for r in (profile.get("repos") or []) if isinstance(r, dict)]

    def parts(kind) -> set[str] | None:
        return repo_parts(kind, answers)

    def unknown(folder: Path) -> tuple[str, str]:
        return (
            "manual",
            f"repo {folder.name}: cannot tell which part it holds ({MANIFEST} has no `repo.kind`; run bootstrap's generate"
            " again to record it); project-only items were not installed into it",
        )

    if (here / MANIFEST).is_file():
        held = parts(manifest_repo(here).get("kind"))
        return ([(here, held, here.name)], []) if held is not None else ([], [unknown(here)])
    out, rejected = [], []
    for i, r in enumerate(repos):
        rel = r.get("path") or r.get("name") or ""
        label = f"repo {r.get('name') or i}"
        problem = repo_path_problem(rel)
        if problem:
            rejected.append(("failed", f"{label}: {problem}; project-only items were not installed into it"))
            continue
        folder = here / os.path.normpath(rel.replace("\\", "/"))
        if not inside(folder, here):
            rejected.append(
                ("failed", f"{label}: {folder} resolves outside {here} (a link?); project-only items were not installed into it")
            )
            continue
        manifest = folder / MANIFEST
        if not manifest.is_file() or manifest.is_symlink():
            rejected.append(("manual", f"{label}: {folder} has no {MANIFEST} (not generated yet?); run `make setup` in it once it exists"))
            continue
        held = parts(manifest_repo(folder).get("kind") or r.get("kind"))
        if held is None:
            rejected.append(unknown(folder))
        elif not any(same_dir(folder, f) for f, _, _ in out):
            out.append((folder, held, PurePosixPath(os.path.normpath(rel.replace("\\", "/"))).as_posix()))
    return out, rejected


def norm_source(src: str | None) -> str:
    """owner/repo, a GitHub URL or a path, compared case-insensitively without .git or a trailing slash."""
    s = (src or "").strip().lower().rstrip("/")
    s = re.sub(r"^(https?://|git@)github\.com[:/]", "", s)
    return s[:-4] if s.endswith(".git") else s


def known_marketplaces() -> dict[str, str]:
    """Marketplace name -> where it comes from, so a look-alike with the same name is never trusted."""
    p = claude("plugin", "marketplace", "list", "--json")
    try:
        rows = json.loads(p.stdout or "[]") if p.returncode == 0 else []
        return {x["name"]: norm_source(x.get("repo") or x.get("url") or x.get("path")) for x in rows}
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
        return {}


def known_mcp_servers(cwd: Path | None = None) -> set[str]:
    p = claude("mcp", "list", cwd=cwd)
    names = set()
    for line in (p.stdout or "").splitlines():
        if ": " in line:
            names.add(line.split(": ", 1)[0].strip())
    return names


def os_key() -> str:
    return {"Darwin": "macos", "Windows": "windows"}.get(platform.system(), "linux")


def cli_command(c: dict) -> str | None:
    """This system's install command of a `cli` part, with `{scripts}` naming this folder (for helpers such as
    jdtls.py that ship with the installer); None when the part has none for this system."""
    command = c.get(os_key())
    return command.replace("{scripts}", shlex.quote(str(Path(__file__).resolve().parent))) if command else None


def skill_paths(s: dict) -> tuple[Path, Path, str]:
    """(where the pinned repo is checked out, the folder skills are linked into, the checkout's folder name)."""
    dirname = re.sub(r"[^A-Za-z0-9._-]+", "__", s["repo"]).strip("_.")
    checkout = Path.home() / ".claude" / "buildstrata" / "skill-repos" / (dirname or "_")
    return checkout, Path.home() / ".claude" / "skills", dirname


def short(text: str) -> str:
    text = (text or "").strip().splitlines()
    return text[-1][:300] if text else ""


# What Claude Code says when a plugin installed but is not ready yet (seen in the group 1 trial, #51).
WARNING = re.compile(r"not installed|not yet set|run /plugin|warning", re.IGNORECASE)


# the "not yet set" sentence ends at a full stop followed by a space or the end, so a dotted plugin id stays inside it
UNSET = re.compile(r"(\d+) userConfig options? not yet set.*?(?:\.(?=\s|$)|$)")
BOILERPLATE = re.compile(r"Successfully (?:installed|updated) plugin: \S+(?: \(scope: \w+\))?")


def warning_steps(key: str, plugin_id: str, warning: str) -> list[str]:
    """The person's steps for a plugin Claude Code installed but says is not ready. Settings it lacks get plain words
    (the trial showed Claude Code's own message, which reads like an error). Anything else it says, past its
    "Successfully installed" line, is kept whole as a step of its own, never cut (#51)."""
    unset = UNSET.search(warning)
    if not unset:
        return [f"{key}: installed, but Claude Code says: {warning}"]
    n = int(unset.group(1))
    steps = [
        f"{short_name(key)} needs {n} setting{'s' * (n != 1)} before you use it: run /plugin configure {plugin_id}"
        " and restart Claude Code if it says the setting applies on restart"
    ]
    rest = BOILERPLATE.sub("", warning[: unset.start()] + warning[unset.end() :]).strip(" .;,—-")
    if rest:  # anything else in the same message, kept whole (review of #77)
        steps.append(f"{key}: installed, but Claude Code also says: {rest}")
    return steps


def install_warning(output: str) -> str:
    """The full warning in `claude plugin install|update --json` output, or ''. The output's shape is not documented,
    so the message is read from a JSON object's `message`, `warning` or `warnings`, else from the text itself."""
    texts: list[str] = []
    try:
        data = json.loads(output or "")
    except ValueError:
        data = None
    if isinstance(data, dict):
        for k in ("message", "warning", "warnings"):
            v = data.get(k)
            texts += [v] if isinstance(v, str) else [str(x) for x in v] if isinstance(v, list) else []
    elif output and output.strip():
        texts.append(output.strip())
    return " ".join(t.strip() for t in texts if WARNING.search(t))


class Installer:
    def __init__(
        self,
        plan: dict,
        include: set[int],
        dry_run: bool,
        answers: dict | None = None,
        plugins: set[str] | None = None,
        targets: list[tuple[Path, set[str], str]] | None = None,
        rejected: list[tuple[str, str]] | None = None,
        repo_mode: bool = False,
    ):
        self.plan, self.include, self.dry_run, self.answers = plan, include, dry_run, answers or {}
        self.report = {
            "installed": [],
            "updated": [],
            "skipped": [],
            "synced": [],
            "failed": [],
            "manual": [],
            "would_install": [],
        }
        rows = plugin_rows() if plugins is None else []
        self.plugins = installed_plugins(rows) if plugins is None else plugins
        self.synced = synced_plugins(rows)
        # project-only plugins already enabled for one folder: (plugin id, folder) from the local and project scopes
        self.project_plugins = [(x["id"], x.get("projectPath")) for x in rows if x.get("scope") in ("local", "project")]
        self.targets = targets or []
        self.rejected = rejected or []  # repos the profile lists that this run will not write into, with the reason
        # `make setup` in one generated repo (its own profile copy): the manual list is for this repo only (#49)
        self.repo_mode = repo_mode
        # Where the parts being installed go: the user's setup, or one repo (scope local, run inside the repo).
        self.scope, self.cwd, self.where = "user", None, ""
        self.mcp_by_dir: dict[str, set[str]] = {}
        self.marketplaces = known_marketplaces()
        self.seen: set[str] = set()
        self.refreshed: set[str] = set()  # marketplaces refreshed this run, each before its first plugin update
        self.mcp = None  # loaded lazily: `claude mcp list` health-checks every server

    def selected(self) -> list[dict]:
        """The user-level items this run installs. Project-only items are in `selected_project`."""
        out = []
        for item in self.plan["items"]:
            if item.get("kind") in ("none", "builtin", "ci", "ours") or item.get("project"):
                continue
            when = item.get("when", "")
            if when == "always" or item.get("id") in self.include or (when != "never" and meets(when, self.answers)):
                out.append(item)
        return out

    def selected_project(self) -> list[tuple[dict, set[str]]]:
        """Project-only items the answers switch on, each with the repo parts (backend, web, mobile) it serves."""
        return project_items(self.plan, self.answers, self.include)

    def requirement_unmet(self, item: dict) -> str:
        """Why this machine cannot take the item (wrong system, a program missing), or ''."""
        req = item.get("requires") or {}
        if req.get("os") and os_key() != req["os"]:
            return req.get("why") or f"needs {req['os']}"
        missing = [c for c in req.get("commands") or [] if not which(c)]
        if missing:
            return (req.get("why") or "needs") + f" (`{'`, `'.join(missing)}` not found)"
        return ""

    def part_on(self, part: dict) -> bool:
        """A part of an item (a plugin group, MCP server or CLI) may carry its own `when`."""
        when = part.get("when") if isinstance(part, dict) else None
        return not when or when == "always" or meets(when, self.answers)

    def manual(self, step: str) -> None:
        if step not in self.report["manual"]:
            self.report["manual"].append(step)

    def done(self, key: str, ok: bool, detail: str = "") -> None:
        progress("installed" if ok else "FAILED", key, detail)
        if ok:
            self.report["installed"].append(key)
        else:
            self.report["failed"].append({"item": key, "error": detail})

    def step(self, key: str, already: bool, action, update=None) -> None:
        """Install `key` with `action`, or, when it is already there, bring it up to date with `update`."""
        if key in self.seen:  # two items can name the same plugin or server
            return
        self.seen.add(key)
        if already and (update is None or self.dry_run):
            progress("already there", key)
            self.report["skipped"].append(key)
        elif already:
            ok, detail = update()
            progress("updated" if ok else "update FAILED", key, "" if ok else detail)
            if ok:
                self.report["updated"].append(key)
            else:
                self.report["failed"].append({"item": key, "error": "update: " + detail})
        elif self.dry_run:
            progress("would install", key)
            self.report["would_install"].append(key)
        else:
            action()

    def install_plugin(self, item: dict) -> None:
        # `plugins` is a list of names from item["marketplace"], or a list of
        # {"marketplace": {...}, "plugins": [...]} groups when they come from several marketplaces.
        groups = item["plugins"]
        if groups and isinstance(groups[0], str):
            groups = [{"marketplace": item["marketplace"], "plugins": groups}]
        for group in groups:
            if self.part_on(group):
                self.install_plugin_group(group["marketplace"], group["plugins"])

    def plugin_ids(self, item: dict, only_on: bool = False) -> list[str]:
        """The item's plugin ids (name@marketplace); with only_on, those in groups the answers switch on."""
        groups = item.get("plugins") or []
        if groups and isinstance(groups[0], str):
            groups = [{"marketplace": item["marketplace"], "plugins": groups}]
        return [f"{n}@{g['marketplace']['name']}" for g in groups if not only_on or self.part_on(g) for n in g["plugins"]]

    def report_leftovers(self) -> None:
        """Install never removes anything. It says how to remove plugins an earlier run left behind: one now
        project-only or retired but still installed user-wide, and a repo-local one the answers no longer call for."""
        for item in self.plan["items"]:
            for pid in item.get("retired") or []:
                if pid in self.plugins:
                    self.manual(
                        f"{pid} was installed user-wide by an earlier run and is no longer in the plan ({item['name']});"
                        f" remove it with `claude plugin uninstall {pid} --scope user`"
                    )
            if item.get("project"):
                for pid in self.plugin_ids(item):
                    if pid in self.plugins:
                        self.manual(
                            f"{pid} is installed user-wide by an earlier run, but it is project-only now (ADR 0014);"
                            f" remove it with `claude plugin uninstall {pid} --scope user`"
                        )
        known = {pid for item in self.plan["items"] if item.get("project") for pid in self.plugin_ids(item)}
        wanted = {
            (pid, str(folder.resolve()))
            for item, parts in self.selected_project()
            for folder, held, _ in self.targets
            if held & parts
            for pid in self.plugin_ids(item, only_on=True)
        }
        for pid, path in self.project_plugins:
            if pid not in known or not path:
                continue
            folder = next((f for f, _, _ in self.targets if same_dir(f, path)), None)
            if folder is not None and (pid, str(folder.resolve())) not in wanted:
                self.manual(
                    f"{pid} is enabled in {path}, but the answers no longer call for it there;"
                    f" remove it by running `claude plugin uninstall {pid} --scope local` in that folder"
                )

    def has_a_plugin(self, item: dict) -> bool:
        """Whether any of the item's plugins is installed (an update that failed still counts as installed)."""
        groups = item["plugins"]
        if groups and isinstance(groups[0], str):
            groups = [{"marketplace": item["marketplace"], "plugins": groups}]
        return any(f"{n}@{g['marketplace']['name']}" in self.plugins or n in self.synced for g in groups for n in g["plugins"])

    def wrong_marketplace(self, mp: dict) -> str:
        """Why a marketplace already on this machine under this name must not be used, or ''."""
        have = self.marketplaces.get(mp["name"])
        if have is None or have == norm_source(mp["source"]):
            return ""
        return (
            f"the marketplace '{mp['name']}' on this machine comes from {have or 'an unknown source'}, "
            f"not {mp['source']}; not installing from it. Check it with `claude plugin marketplace list`"
        )

    def install_plugin_group(self, mp: dict, names: list[str]) -> None:
        for name in names:
            plugin_id = f"{name}@{mp['name']}"
            key = plugin_id + self.where
            # synced from the person's Claude account: it loads already (ADR 0020), whatever a marketplace of the same
            # name on this machine is, since nothing is installed from it (review of #77)
            if self.scope == "user" and plugin_id not in self.plugins and name in self.synced:
                if key not in self.seen:
                    self.seen.add(key)
                    progress("synced from your Claude account", key)
                    self.report["synced"].append(key)
                continue
            wrong = self.wrong_marketplace(mp)
            if wrong:
                if key not in self.seen:
                    self.seen.add(key)
                    self.done(key, False, wrong)
                continue

            scope, cwd = self.scope, self.cwd

            def act(plugin_id=plugin_id, key=key, scope=scope, cwd=cwd):
                # The marketplace (a catalogue; it loads nothing) is known user-wide, so its source is checked once.
                if mp["name"] not in self.marketplaces:
                    p = claude("plugin", "marketplace", "add", mp["source"], "--scope", "user", "--json")
                    if p.returncode != 0:
                        return self.done(key, False, "marketplace add: " + short(p.stdout or p.stderr))
                    self.marketplaces[mp["name"]] = norm_source(mp["source"])
                p = claude("plugin", "install", plugin_id, "--scope", scope, "--json", cwd=cwd)
                # the --json result is for install_warning below; the progress line shows it only on a failure (#98)
                self.done(key, p.returncode == 0, "" if p.returncode == 0 else short(p.stderr or p.stdout))
                if p.returncode == 0 and (warning := install_warning(p.stdout)):
                    for step in warning_steps(key, plugin_id, warning):
                        self.manual(step)
                if p.returncode == 0:
                    if scope == "user":
                        self.plugins.add(plugin_id)
                    else:
                        self.project_plugins.append((plugin_id, str(cwd)))

            def upd(plugin_id=plugin_id, key=key, scope=scope, cwd=cwd):
                if mp["name"] not in self.refreshed:  # only this verified marketplace, once a run
                    claude("plugin", "marketplace", "update", mp["name"])
                    self.refreshed.add(mp["name"])
                p = claude("plugin", "update", plugin_id, "--scope", scope, "--json", cwd=cwd)
                if p.returncode == 0 and (warning := install_warning(p.stdout)):
                    self.manual(f"{key}: updated, but Claude Code says: {warning}")
                return p.returncode == 0, short(p.stdout or p.stderr)

            if scope == "user":
                already = plugin_id in self.plugins
            else:
                already = any(i == plugin_id and same_dir(path, cwd) for i, path in self.project_plugins if path)
            self.step(key, already, act, upd)

    def install_mcp(self, item: dict) -> None:
        servers = item["mcp"] if isinstance(item["mcp"], list) else [item["mcp"]]
        for m in servers:
            if self.part_on(m):
                self.install_one_mcp(m)

    def install_one_mcp(self, m: dict) -> None:
        key = f"mcp:{m['name']}" + self.where
        scope, cwd = self.scope, self.cwd
        if scope == "user":
            if self.mcp is None:
                self.mcp = known_mcp_servers()
            known = self.mcp
        else:  # `claude mcp list` inside the repo also shows the servers set for that folder only
            known = self.mcp_by_dir.setdefault(str(cwd), known_mcp_servers(cwd))

        def act():
            if m.get("url"):
                cmd = ["mcp", "add", "--scope", scope, "--transport", m.get("transport", "http"), m["name"], m["url"]]
            else:
                cmd = ["mcp", "add", "--scope", scope]
                for k, v in (m.get("env") or {}).items():
                    cmd += ["-e", f"{k}={v}"]
                cmd += [m["name"], "--", m["command"], *m.get("args", [])]
            p = claude(*cmd, cwd=cwd)
            self.done(key, p.returncode == 0, short(p.stderr or p.stdout))

        self.step(key, m["name"] in known, act)

    def install_cli(self, item: dict) -> None:
        c = item["cli"]
        if not self.part_on(c):
            return
        check = c.get("check")
        key = f"cli:{item['name']}"
        if check and f"check:{check}" in self.seen:  # two items can install the same program (e.g. gh)
            return
        if check:
            self.seen.add(f"check:{check}")
        found = run(check, shell=True) if check else None
        # an older version than the pin is installed again; one that prints no version is left alone
        already = found is not None and found.returncode == 0 and pin_status(c, found.stdout + found.stderr) is not False
        command = cli_command(c)
        if not already and not command:
            self.manual(f"{item['name']}: no automatic install on this system; see {item.get('upstream', 'its docs')}")
            return
        tool = command.split()[0] if command else ""
        if not already and tool not in ("irm", "iwr") and not which(tool):
            self.manual(f"{item['name']}: its program was not installed: it needs `{tool}`. Install `{tool}`, then run: {command}")
            return

        def act():
            # Windows runs shell=True commands in cmd.exe; PowerShell one-liners need PowerShell.
            if os_key() == "windows" and re.search(r"\b(irm|iwr|iex)\b", command):
                p = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command])
            else:
                p = run(command, shell=True)
            self.done(key, p.returncode == 0, short(p.stderr or p.stdout))

        self.step(key, already, act)

    def install_skills(self, item: dict) -> None:
        s = item["skills"]
        key = "skills:" + ",".join(Path(rel).name for rel in s["paths"]) + f" ({s['repo']})" + self.where
        checkout, dest_root, dirname = skill_paths(s)
        repo = self.cwd if self.scope != "user" else None
        if repo is not None:  # project-only: linked into the repo's own .claude/skills, kept out of git
            dest_root = repo / ".claude" / "skills"

        def fetch() -> str:
            """Check out exactly the pinned commit; returns an error, or '' when HEAD is the pin."""
            ref = s.get("ref", "")
            if not re.fullmatch(r"[0-9a-f]{40}", ref):
                return "not pinned to a commit (skills.ref); not installing unreviewed code"
            if not dirname:
                return f"skills.repo {s['repo']!r} is not a repository"
            if not shutil.which("git"):
                return "git is not installed"
            url = s["repo"] if ("://" in s["repo"] or s["repo"].startswith("/")) else f"https://github.com/{s['repo']}.git"
            if (checkout / ".git").exists():
                origin = run(["git", "-C", str(checkout), "remote", "get-url", "origin"]).stdout.strip()
                if norm_source(origin) != norm_source(url):
                    return f"the origin of {checkout} is {origin or 'missing'}, not {url}; remove it and run again"
                if run(["git", "-C", str(checkout), "status", "--porcelain"]).stdout.strip():
                    return f"{checkout} has local changes; remove it (or move your edits out) and run again"
            else:
                checkout.mkdir(parents=True, exist_ok=True)
                for cmd in (["git", "init", "-q", str(checkout)], ["git", "-C", str(checkout), "remote", "add", "origin", url]):
                    p = run(cmd)
                    if p.returncode != 0:
                        return short(p.stderr)
            head = run(["git", "-C", str(checkout), "rev-parse", "HEAD"]).stdout.strip()
            if head != ref:
                for cmd in (
                    ["git", "-C", str(checkout), "fetch", "-q", "--depth", "1", "origin", ref],
                    ["git", "-C", str(checkout), "checkout", "-q", "--detach", "FETCH_HEAD"],
                ):
                    p = run(cmd)
                    if p.returncode != 0:
                        return short(p.stderr)
            if run(["git", "-C", str(checkout), "rev-parse", "HEAD"]).stdout.strip() != ref:
                return f"checkout is not at the pinned commit {ref}"
            return ""

        def act():
            error = fetch()
            if error:
                return self.done(key, False, error)
            missing = [rel for rel in s["paths"] if not (checkout / rel / "SKILL.md").exists()]
            if missing:  # check every folder before linking any, so a run never half-installs an item
                return self.done(key, False, f"{', '.join(missing)}: SKILL.md not found upstream")
            if repo is not None:  # never write through a link out of the repo
                link = linked_part(repo, SKILL_PATHS)
                if link:
                    return self.done(key, False, f"{repo / link} is a symlink; not writing through it")
                if not inside(dest_root, repo):
                    return self.done(key, False, f"{dest_root} resolves outside {repo}; not writing there")
            dest_root.mkdir(parents=True, exist_ok=True)
            for rel in s["paths"]:
                link = dest_root / Path(rel).name
                if link.is_symlink() and not link.exists():
                    link.unlink()  # a broken link from an earlier checkout
                if not link.exists():
                    try:
                        link.symlink_to(checkout / rel, target_is_directory=True)
                    except OSError as e:
                        if os_key() == "windows":
                            self.manual(
                                "Linking skills needs Windows Developer Mode (Settings > System > For developers);"
                                " turn it on and run the install again"
                            )
                        return self.done(key, False, f"cannot link {link}: {e}")
            if repo is not None:
                self.exclude_from_git(repo, [f"/.claude/skills/{Path(rel).name}" for rel in s["paths"]], item)
            self.done(key, True)

        names = [Path(rel).name for rel in s["paths"]]

        def upd():
            if not checkout.exists():  # linked from somewhere else (the person's own copy): leave it alone
                return True, ""
            error = fetch()  # moves to the commit the plan pins now; never to an unreviewed upstream head
            return not error, error

        self.step(key, all((dest_root / n).exists() for n in names), act, upd)

    def exclude_from_git(self, repo: Path, patterns: list[str], item: dict) -> None:
        """Keep machine-specific links out of commits with the repo's own `info/exclude` (never committed). In a
        worktree or submodule `.git` is a file, so git says where the file is (`git rev-parse --git-path`)."""
        keep = f"keep {', '.join(patterns)} out of commits"
        link = linked_part(repo, GIT_PATHS)
        if link:
            self.manual(f"{item['name']}: {repo / link} is a symlink, left unchanged; {keep}")
            return
        dot_git = repo / ".git"
        if dot_git.is_dir():
            exclude = dot_git / "info" / "exclude"
            if not inside(exclude, repo):
                self.manual(f"{item['name']}: {exclude} resolves outside {repo}; {keep}")
                return
        elif dot_git.is_file() and shutil.which("git"):
            p = run(["git", "-C", str(repo), "rev-parse", "--git-path", "info/exclude"])
            exclude = (repo / p.stdout.strip()) if p.returncode == 0 and p.stdout.strip() else None
            if exclude is None or exclude.is_symlink() or exclude.parent.is_symlink():
                self.manual(f"{item['name']}: cannot find the git exclude file of {repo} safely; {keep}")
                return
        else:
            self.manual(f"{item['name']}: {repo} is not a git repository yet; {keep}")
            return
        if exclude.parent.is_symlink():
            self.manual(f"{item['name']}: {exclude.parent} is a symlink, left unchanged; {keep}")
            return
        try:
            # Opened with O_NOFOLLOW: a link swapped in after the checks above makes the open fail, not read or write
            # through it. Read first, and open for writing only when a pattern is new, so no empty file is made (#60).
            text = ""
            if exclude.exists() or exclude.is_symlink():
                with os.fdopen(os.open(exclude, os.O_RDONLY | NOFOLLOW), encoding="utf-8", errors="replace") as f:
                    text = f.read()
            new = [p for p in patterns if p not in text.splitlines()]
            if not new:
                return
            exclude.parent.mkdir(parents=True, exist_ok=True)
            with os.fdopen(os.open(exclude, os.O_WRONLY | os.O_APPEND | os.O_CREAT | NOFOLLOW, 0o644), "w", encoding="utf-8") as f:
                f.write(("\n" if text and not text.endswith("\n") else "") + "\n".join(new) + "\n")
        except OSError as e:
            self.manual(f"{item['name']}: could not write {exclude} ({e}); {keep}")

    def apply_settings(self, item: dict) -> None:
        """Merge keys into a JSON settings file (e.g. a tool's telemetry opt-out); other keys are kept."""
        for entry in item["settings"]:
            path = Path(entry["path"]).expanduser()
            key = f"settings:{entry['path']}"
            if path.is_symlink():
                self.seen.add(key)
                self.done(key, False, f"{path} is a symlink, left unchanged; set {entry['json']} in it yourself")
                continue
            try:
                current = json.loads(path.read_text()) if path.exists() else {}
            except (OSError, json.JSONDecodeError) as e:
                self.seen.add(key)
                self.done(key, False, f"cannot read {path}, left unchanged: {e}")
                continue
            if not isinstance(current, dict):
                self.seen.add(key)
                self.done(key, False, f"{path} is not a JSON object, left unchanged")
                continue
            # type-strict: 0 is not False and 1 is not True here
            already = all(k in current and type(current[k]) is type(v) and current[k] == v for k, v in entry["json"].items())

            def act(path=path, key=key, current=current, entry=entry):
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_name(path.name + ".buildstrata-tmp")
                tmp.write_text(json.dumps({**current, **entry["json"]}, indent=2) + "\n")
                os.replace(tmp, path)  # atomic: a crash leaves the old file, not half a new one
                self.done(key, True)

            self.step(key, already, act)

    def run(self) -> dict:
        for item in self.selected():
            self.install_item(item)
        self.install_project_items()
        self.report_leftovers()
        return self.report

    def install_project_items(self) -> None:
        """Project-only items: into each repo that holds a part they serve, with scope local (run inside the repo)."""
        chosen = self.selected_project()
        if chosen:
            for status, reason in self.rejected:
                if status == "failed":
                    self.done("repos: " + reason.split(":", 1)[0], False, reason)
                else:
                    self.manual(reason)
        for item, parts in chosen:
            unmet = self.requirement_unmet(item)
            if unmet:
                self.manual(f"{item['name']}: not installed on this machine: {unmet}")
                continue
            repos = [(folder, label) for folder, held, label in self.targets if held & parts]
            if not repos and self.repo_mode:
                # It serves a part another repo holds: that repo's `make setup` installs it and lists its
                # after_install steps, so this repo lists neither (#49).
                continue
            if not repos:
                self.manual(
                    f"{item['name']}: project-only, so it installs into the generated repos ({', '.join(sorted(parts))});"
                    " run `make setup` in each repo once they exist"
                )
                continue
            for folder, label in repos:
                link = linked_part(folder, claude_paths(item))
                if link:
                    self.done(f"{item['name']} [{label}]", False, f"{folder / link} is a symlink; not writing through it")
                    continue
                self.scope, self.cwd, self.where = "local", folder, f" [{label}]"
                try:
                    self.install_item(item, after=False)
                finally:
                    self.scope, self.cwd, self.where = "user", None, ""
                if item.get("plugins") and not self.dry_run:
                    # Claude Code records local-scope plugins in the repo's .claude/settings.local.json: keep it out of git.
                    self.exclude_from_git(folder, ["/.claude/settings.local.json"], item)
            self.after_install(item)

    def install_item(self, item: dict, after: bool = True) -> None:
        # One item can need several parts (e.g. a plugin plus its MCP server and CLI): install each part present.
        # A CLI (a language server, say) is a program on the machine, so it is installed once, not per repo.
        parts = (
            ("plugins", self.install_plugin),
            ("mcp", self.install_mcp),
            ("cli", self.install_cli),
            ("skills", self.install_skills),
            ("settings", self.apply_settings),
        )
        if not item.get("project"):
            unmet = self.requirement_unmet(item)
            if unmet:
                self.manual(f"{item['name']}: not installed on this machine: {unmet}")
                return
        for field, handler in parts:
            if not item.get(field):
                continue
            if field == "settings" and item.get("plugins") and not self.dry_run and not self.has_a_plugin(item):
                # The tool is not on this machine (its install failed or was refused): say so rather than skip silently.
                for entry in item["settings"]:
                    self.manual(f"Once {item['name']} is installed, set {json.dumps(entry['json'])} in {entry['path']}")
                continue
            try:
                handler(item)
            except (subprocess.TimeoutExpired, OSError, KeyError) as e:
                self.done(f"{field}:{item.get('name')}{self.where}", False, f"{type(e).__name__}: {e}")
        if after:
            self.after_install(item)

    def after_install(self, item: dict) -> None:
        for step in item.get("after_install") or []:
            if isinstance(step, dict):  # a step for one part only: {"when": ..., "step": ...}
                if step.get("setup_runs") and self.repo_mode:
                    continue  # the repo's `make setup` has just done it
                if self.part_on(step):
                    self.manual(step["step"])
            else:
                self.manual(step)


MARKS = {"ok": "✅", "updated": "🔄", "failed": "❌", "yours": "👉", "optional": "🟡"}  # all two cells wide
COLOURS = {"ok": "32", "updated": "32", "failed": "31", "yours": "36", "optional": "33"}
WIDTH, LABEL = 100, 14


def upper_first(text: str) -> str:
    return text[:1].upper() + text[1:]


def short_name(key: str) -> str:
    """superpowers@claude-plugins-official -> superpowers; skills:grill-me -> grill-me; mcp:sentry -> sentry."""
    name = re.sub(r"^(skills|mcp|cli):", "", key)
    repo = re.search(r" \[[^\]]*\]$", name)  # a project-only item keeps its repo, so two repos' copies differ
    name = re.sub(r"\s*[(\[].*$", "", name).split("@")[0]  # no "(owner/repo)"
    return name + (repo.group(0) if repo else "")


def count(keys: list[str]) -> str:
    """'2 plugins and 3 skills', counting each skill of a group, for the verdict."""
    words = {
        "Plugins": ("plugin", "plugins"),
        "Skills": ("skill", "skills"),
        "MCP servers": ("MCP server", "MCP servers"),
        "Tools": ("tool", "tools"),
    }
    parts = []
    for line in by_kind(keys):
        title, names = line.split(": ", 1)
        n = len(names.split(", "))
        parts.append(f"{n} {words[title][n != 1]}")
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def by_kind(keys: list[str]) -> list[str]:
    """`Plugins: a, b` lines, one per kind of thing, in a fixed order."""
    kinds = (  # prefixes first, so a `cli:` or `mcp:` key holding an @ is never taken for a plugin
        ("Skills", lambda k: k.startswith("skills:")),
        ("MCP servers", lambda k: k.startswith("mcp:")),
        ("Plugins", lambda k: "@" in k and not k.startswith(("cli:", "settings:"))),
    )
    groups, left = {}, list(keys)
    for title, belongs in kinds:
        groups[title] = [k for k in left if belongs(k)]
        left = [k for k in left if k not in groups[title]]
    lines = []
    for title in ("Plugins", "Skills", "MCP servers"):  # shown in this order
        names = [n for k in groups[title] for n in short_name(k).split(",")]
        if names:
            lines.append(f"{title}: {', '.join(names)}")
    if left:
        lines.append("Tools: " + ", ".join(short_name(k) for k in left))
    return lines


KINDS = ("Plugins", "Skills", "MCP servers", "Tools")
METER = 20  # cells in the Set up meter, as in doctor's Ready meter


def kind_of(key: str) -> str:
    """Which scoreboard row a key belongs to; prefixes first, so a `cli:` key holding an @ is never a plugin."""
    if key.startswith("skills:"):
        return "Skills"
    if key.startswith("mcp:"):
        return "MCP servers"
    if "@" in key and not key.startswith(("cli:", "settings:")):
        return "Plugins"
    return "Tools"


def units(key: str) -> list[str]:
    """The names one key stands for: a skills key can link several skills."""
    return [n.strip() for n in short_name(key).split(",") if n.strip()]


def render(r: dict, profile: str | None, colour: bool = False, dry_run: bool = False) -> str:
    """The report the skill shows as it is (design B, as doctor's): the headline, a Set up meter, the person's steps
    as a checklist (loading the plugins first), one row per kind of thing, then the optional steps, what failed and
    the names. Rows and sections with nothing in them are left out (#73)."""

    def paint(key: str, text: str) -> str:
        return f"\033[{COLOURS[key]}m{text}\033[0m" if colour and text else text

    def wrap(text: str, indent: str, first: str) -> list[str]:
        return textwrap.wrap(
            text, WIDTH, initial_indent=first, subsequent_indent=indent, break_on_hyphens=False, break_long_words=False
        ) or [first.rstrip()]

    dry = dry_run or bool(r.get("would_install"))
    fields = ("installed", "updated", "skipped", "synced")
    done_n = sum(len(units(k)) for f in fields for k in r.get(f, []))
    failed_n = len(r["failed"])
    steps = [m for m in r["manual"] if not m.startswith("Optional")]
    optional = [re.sub(r"^Optional[,:]?\s*", "", m) for m in r["manual"] if m.startswith("Optional")]
    new = r["installed"] + r["updated"]
    if not dry and any(kind_of(k) == "Plugins" for k in new):
        # loading new plugins is the person's first step: no tool can type it (#77); only plugins need it
        load = "Load them now: type /reload-plugins (/reload-plugins --force if it says it would reset the cache). No restart needed."
        if any(k.endswith("]") for k in new):  # project-only keys end in " [repo]"
            load += " In each repo, open Claude Code there, or type /reload-plugins in a session already open in it."
        steps = [load] + steps
    if not dry and any(kind_of(k) == "MCP servers" for k in new):
        added = ", ".join(short_name(k) for k in new if kind_of(k) == "MCP servers")
        steps.append(f"Check that /mcp lists {added}; if one is missing, restart Claude Code.")

    # 1. the headline
    names = ", ".join(
        f"{count(r[f])} {w}"
        for f, w in (
            ("installed", "installed"),
            ("updated", "updated"),
            ("skipped", "already there"),
            ("synced", "synced from your Claude account"),
        )
        if r.get(f)
    )
    if dry:
        head = (
            f"Dry run: {count(r['would_install'])} would be installed." if r.get("would_install") else "Dry run: nothing new to install."
        ) + " Nothing was changed."
    elif failed_n:
        lead, key = "Done, with problems:", "failed"
        head = f"{lead} {failed_n} failed." + (f" {upper_first(names)}." if names else "")
    elif steps:
        left = f"{len(steps)} step{'s' * (len(steps) != 1)} left, all yours." if len(steps) != 1 else "1 step left, yours."
        lead, key = left, "yours"
        head = f"{left} " + (f"Everything else is done: {names}." if names else "Nothing else to do.")
    else:
        head = "Done: " + (names or "nothing to do") + ". Nothing failed."
    out = wrap(head, "", "")  # wrapped plain, painted after: colour codes must not count toward the width
    if not dry and (failed_n or steps):
        out[0] = out[0].replace(lead, paint(key, lead), 1)
    # 2. the meter: what is done out of what this run is about, the person's steps included
    if not dry and done_n + failed_n + len(steps):
        total = done_n + failed_n + len(steps)
        filled = min(METER - 1, max(1 if done_n else 0, round(METER * done_n / total))) if done_n < total else METER
        out += ["", f"Set up  {paint('ok', '▓' * filled)}{'░' * (METER - filled)}  {done_n} of {total}"]
    # 3. the person's steps, as a checklist
    if steps:
        out.append("")
        for n, step in enumerate(steps, 1):
            out += wrap(step, " " * 8, f"  ☐ {n:<3} ")
    # 4. one row per kind
    rows = []
    for kind in KINDS:
        have = [k for f in fields for k in r.get(f, []) if kind_of(k) == kind]
        bad = [x for x in r["failed"] if kind_of(x["item"]) == kind]
        todo = [k for k in r.get("would_install", []) if kind_of(k) == kind]
        if not (have or bad or todo):
            continue
        n_have, n_all = sum(len(units(k)) for k in have), sum(len(units(k)) for k in have + todo) + len(bad)
        how = ", ".join(
            f"{sum(len(units(k)) for k in r.get(f, []) if kind_of(k) == kind)} {w}"
            for f, w in (
                ("installed", "installed"),
                ("updated", "updated"),
                ("skipped", "already there"),
                ("synced", "synced from your Claude account"),
            )
            if any(kind_of(k) == kind for k in r.get(f, []))
        )
        if todo:
            how = ", ".join(x for x in (how, f"{sum(len(units(k)) for k in todo)} to install") if x)
        mark = "failed" if bad else "ok"
        if bad:
            how = ", ".join(x for x in (how, f"{len(bad)} failed") if x)
        tally = f"{n_have} of {n_all}"
        first, *rest = wrap(how, " " * 29, f"  {kind.ljust(12)}{MARKS[mark]}  {tally.ljust(9)}  ")
        rows += [first.replace(tally, paint(mark, tally), 1), *rest]
    if optional:
        n = str(len(optional))
        first, *rest = wrap("see below, only if you want them", " " * 29, f"  {'Optional'.ljust(12)}{MARKS['optional']}  {n.ljust(9)}  ")
        rows += [first.replace(f"  {n}", f"  {paint('optional', n)}", 1), *rest]
    if rows:
        out += [""] + rows
    # 5. the details
    for title, lines in (
        ("Failed", [f"{f['item']}: {f['error']}" for f in r["failed"]]),
        ("Optional", optional),
    ):
        if lines:
            out += ["", paint("failed" if title == "Failed" else "optional", title)]
            for line in lines:
                out += wrap(line, "    ", "  • ")
    footer = []
    for f, w in (("installed", "Installed"), ("updated", "Updated"), ("would_install", "Would install")):
        for line in by_kind(r.get(f, [])):
            title, names = line.split(": ", 1)
            title = title if title.startswith("MCP") else title.lower()
            footer += wrap(f"{w} {title}: {names}", "  ", "")
    if r.get("synced"):
        footer += wrap(
            "Synced from your Claude account (matched by name), not installed again: " + ", ".join(short_name(k) for k in r["synced"]),
            "  ",
            "",
        )
    if r["skipped"]:
        footer += wrap(f"Already there, left as they are: {len(r['skipped'])} item{'s' * (len(r['skipped']) != 1)}", "  ", "")
    where = {None: "for the core set (no project-profile.yaml in this folder)", "answers": "with the answers passed in"}.get(
        profile, f"with {profile}"
    )
    footer.append(f"Buildstrata {plugin_version()} {'would set up' if dry else 'set up'} this machine {where}.")
    out += [""] + [f"\033[2m{x}\033[0m" if colour else x for x in footer]
    return "\n".join(out)


def plugin_version() -> str:
    try:
        return json.loads((Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json").read_text()).get("version", "")
    except (OSError, ValueError, AttributeError):
        return ""


def print_human(r: dict, profile: str | None = None, dry_run: bool = False) -> None:
    print(render(r, profile, colour=sys.stdout.isatty() and not os.environ.get("NO_COLOR"), dry_run=dry_run))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    ap.add_argument("--include", default="", help="comma-separated item ids the project profile switches on")
    ap.add_argument("--profile", type=Path, help="project-profile.yaml: install the items its answers switch on (needs PyYAML)")
    ap.add_argument("--answers", help='the profile\'s answers as JSON, e.g. \'{"F8": "Sentry"}\' (instead of --profile)')
    ap.add_argument("--dry-run", action="store_true", help="show what would be installed; change nothing")
    ap.add_argument("--json", action="store_true", help="print the report as one JSON line")
    a = ap.parse_args()
    if not (a.profile or a.answers) and Path("project-profile.yaml").is_file():
        a.profile = Path("project-profile.yaml")  # the folder's own profile, so nobody has to look for it first (#73)

    if not shutil.which("claude"):
        print("Claude Code's `claude` command is not on PATH. Install Claude Code first: https://code.claude.com", file=sys.stderr)
        return 2
    try:
        plan = json.loads(a.plan.read_text())
        include = {int(x) for x in a.include.split(",") if x.strip()}
        answers = json.loads(a.answers) if a.answers else {}
        profile: dict = {}
    except (OSError, ValueError) as e:
        print(f"Cannot read the install plan, --include or --answers: {e}", file=sys.stderr)
        return 2
    if a.profile:
        try:
            import yaml  # optional: the script otherwise needs only the standard library
        except ImportError:
            print(
                "Reading the profile needs PyYAML. Run this script with `uv run --no-project --with pyyaml python3 ...`, or install"
                " PyYAML. (--answers '<json>' installs only the user-level set, never a profile's repos.)",
                file=sys.stderr,
            )
            return 2
        try:
            profile = yaml.safe_load(a.profile.read_text()) or {}
            answers = profile_answers(profile)
        except (OSError, yaml.YAMLError) as e:
            print(f"Cannot read {a.profile}: {e}", file=sys.stderr)
            return 2

    targets, rejected = repo_targets(a.profile, profile, answers) if a.profile else ([], [])
    repo_mode = bool(a.profile) and (a.profile.resolve().parent / MANIFEST).is_file()
    report = Installer(plan, include, a.dry_run, answers, targets=targets, rejected=rejected, repo_mode=repo_mode).run()
    if a.json:
        print(json.dumps(report))
    else:
        print_human(report, str(a.profile) if a.profile else ("answers" if a.answers else None), dry_run=a.dry_run)
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
