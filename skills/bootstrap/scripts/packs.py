"""Stack packs: load and validate `stack-packs/<id>/pack.yaml` (ADR 0009).

A pack is data that later becomes commands run on a developer's machine, so the format is strict:
unknown keys are problems, and every argv element must be free of shell syntax. The field reference
is in stack-packs/README.md.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import yaml
from conditions import evaluate, parse

# `health` is left out only by a mobile app pack (E2): a mobile app is not a server.
TOP_KEYS = ("id", "matches", "toolchain", "create", "commands")
OPTIONAL_TOP_KEYS = (
    "health",
    "coverage",
    "compose",
    "when",
    "bundle",
    "config_check",
    "contract",
    "seed_file",
    "admin",
    "secrets",
    "fixed",
)
ENV_NAME = re.compile(r"[A-Z][A-Z0-9_]*")
FILE_KEYS = {
    "config_check": "internal/config/config.go",
    "contract": "openapi.yaml",
    "seed_file": "scripts/seed.py",
}  # relative files of the starter
COVERAGE_FORMATS = ("cobertura", "lcov", "jacoco", "go", "simplecov")  # what check_coverage.py reads
TOOLCHAINS = (
    "python-uv",
    "node-pnpm",
    "ruby-bundler",
    "java-maven",
    "go",
    "rust-cargo",
    "flutter",
    "php-composer",
    "dotnet",
    "native-mobile",
    "mise",  # any tools mise can install, listed in `tools`: only in a project's own pack (ADR 0047)
)
# toolchains whose first floor entry templates may read, and the value name it gets
FLOOR_VALUES = {
    "python-uv": "python_version",
    "node-pnpm": "node_version",
    "ruby-bundler": "ruby_version",
    "java-maven": "java_version",
    "go": "go_version",
    "rust-cargo": "rust_version",
    "flutter": "flutter_version",
    "php-composer": "php_version",
    "dotnet": "dotnet_version",
}
KINDS = ("generator", "template", "none")
COMMANDS = ("install", "dev", "build", "test", "lint", "format", "typecheck", "migrate", "migration", "seed", "shell", "e2e")
# The `pack.<name>` values templates may use (see pack_values).
VALUE_NAMES = (
    "id",
    "toolchain",
    "python_version",
    "node_version",
    "pnpm_version",
    "ruby_version",
    "java_version",
    "go_version",
    "rust_version",
    "flutter_version",
    "flutter_commit",
    "php_version",
    "dotnet_version",
    "mise_version",
    "tool_versions",  # a mise pack's lines for .tool-versions
    "health_path",
    "health_port",
    "image",  # "yes" when the app is a server that gets a Docker image, else "no" (mobile, infrastructure)
    "bundle_dir",  # a web pack's client build folder (H10, ADR 0030)
    "config_check",  # the file that checks the settings at startup (D17, #106)
    "contract",  # the committed OpenAPI document clients read (#166)
    "seed_file",  # where seed code goes (F16, #159)
    # set only when the repo has a coverage gate (coverage_values)
    "coverage",
    "coverage_min",
    "coverage_scope",
    "coverage_report",
    "coverage_logic",  # the gate measures the logic scope
    "coverage_todo",  # an answer asks for a coverage target this repo has no gate for
) + COMMANDS
# What neither a generator nor a project's own pack may put in a repo, at any depth, compared in lower case: git's own
# folder (hooks run on commit), and files (nested ones too) that Claude Code, GitHub, Husky or pnpm run or obey without being asked.
UNSAFE_PARTS = {".git", "git~1"}  # `git~1` is the NTFS short name of `.git`
NAME_DROP = (
    "agents.md",
    "claude.md",
    "claude.local.md",
    ".mcp.json",
    ".pnpmfile.cjs",
    ".pnpmfile.mjs",
)
PROTECTED_FOLDERS = (".github", ".claude", ".buildstrata", ".husky")
# The version check of each toolchain. It runs for the preview, before any yes, so a project's pack cannot choose it.
VERSION_CHECKS = {
    "python-uv": ["uv", "python", "list"],
    "node-pnpm": ["node", "--version"],
    "ruby-bundler": ["ruby", "--version"],
    "java-maven": ["java", "-version"],
    "go": ["go", "version"],
    "rust-cargo": ["cargo", "--version"],
    "flutter": ["flutter", "--version"],
    "php-composer": ["php", "--version"],
    "dotnet": ["dotnet", "--version"],
    "native-mobile": ["java", "-version"],
    "mise": ["mise", "--version"],
}
DROP_ALWAYS = ("AGENTS.md", ".github/**", ".claude/**", "node_modules/**", ".venv/**")
NAME = "{name}"  # the project name; only as a whole element of create.run
PORT = "{port}"  # the port number; only in health.port_arg, as a whole element or part of one
CWDS = ("parent", "project")
# `#` only inside an argument (`--lib-alias=#lib`): at the start of a word a shell would read a comment.
SAFE = re.compile(r"[A-Za-z0-9_./:=@+,%-][A-Za-z0-9_./:=@+,%#-]*")
# coverage.run may also hold globs (`--coverage.include=src/**/*.ts`); every argv is rendered with shlex.join, so
# a shell never expands them.
SAFE_GLOB = re.compile(r"[A-Za-z0-9_./:=@+,%*{}-]+")
GLOB = re.compile(r"[A-Za-z0-9_./*{},@+-]+")
PINNED = re.compile(r"==|@\d|_\d|^(--version|bootVersion)=\d")
VERSION = re.compile(r"\d+(\.\d+)*")
MISE_TOOL = re.compile(r"[a-z0-9][a-z0-9._-]*")  # a name in mise's registry; never a backend (npm:x) or an option
MISE_PIN = re.compile(r"\d[A-Za-z0-9.+_-]*")  # an exact version, such as 1.19.0-otp-28; never `latest`


class PackError(Exception):
    """One or more packs are invalid. `problems` holds every one."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


class Pack(dict):
    """A loaded pack.yaml. `folder` is where it was read from (generation finds `files/` there); it is an
    attribute, not a key, so the mapping stays exactly what the file says."""

    def __init__(self, data: dict, folder: Path):
        super().__init__(data)
        self.folder = folder
        self.project = False  # True for a pack made for one project, not a tested starter (ADR 0047)


def _keys(value, where: str, required: tuple, optional: tuple, out: list[str]) -> bool:
    """True when `value` is a mapping; reports missing and unknown keys."""
    if not isinstance(value, dict):
        out.append(f"{where}: must be a mapping")
        return False
    out += [f"{where}: missing {k}" for k in required if k not in value]
    out += [f"{where}: unknown key {k}" for k in value if k not in required + optional]
    return True


def _argv(value, where: str, out: list[str], placeholder: bool = False, safe: re.Pattern = SAFE) -> None:
    if not isinstance(value, list) or not value:
        out.append(f"{where}: must be a non-empty argv list")
        return
    for element in value:
        if placeholder and element == NAME:
            continue
        if not isinstance(element, str) or not safe.fullmatch(element):
            out.append(f"{where}: unsafe argv element {element!r}")


def _coverage(value, where: str, out: list[str]) -> None:
    """How the pack measures unit-test coverage (issue #54): the run that writes a report, and which files count."""
    if not _keys(value, where, ("run", "report", "format", "all", "logic"), ("exclude", "prefix"), out):
        return
    if "run" in value:
        _argv(value["run"], f"{where}.run", out, safe=SAFE_GLOB)
    report = value.get("report")
    if "report" in value and not (
        isinstance(report, str) and SAFE.fullmatch(report) and not report.startswith("/") and ".." not in report.split("/")
    ):
        out.append(f"{where}.report: must be a path inside the repo")
    if "format" in value and value["format"] not in COVERAGE_FORMATS:
        out.append(f"{where}.format: must be one of {', '.join(COVERAGE_FORMATS)}")
    if "prefix" in value and not (isinstance(value["prefix"], str) and GLOB.fullmatch(value["prefix"]) and value["prefix"].endswith("/")):
        out.append(f"{where}.prefix: must be a folder path ending in /")
    for key, required in (("all", True), ("logic", True), ("exclude", False)):
        if key not in value:
            continue
        globs = value[key]
        if not (isinstance(globs, list) and (globs or not required) and all(isinstance(g, str) and GLOB.fullmatch(g) for g in globs)):
            out.append(f"{where}.{key}: must be a {'non-empty ' if required else ''}list of globs")


def _toolchain(value, where: str, out: list[str]) -> None:
    if not _keys(value, where, ("name", "floor", "check"), ("pnpm", "commit", "tools", "manifest"), out):
        return
    if value.get("name") == "mise":
        tools, manifest = value.get("tools"), value.get("manifest")
        if not (
            isinstance(tools, dict)
            and tools
            and all(isinstance(t, str) and MISE_TOOL.fullmatch(t) for t in tools)
            and all(isinstance(v, str) and MISE_PIN.fullmatch(v) for v in tools.values())
        ):
            out.append(f"{where}.tools: a mise pack needs {{tool: 'exact version'}}, with names from mise's registry")
        if not (isinstance(manifest, str) and SAFE.fullmatch(manifest) and manifest[0] != "/" and ".." not in manifest.split("/")):
            out.append(f"{where}.manifest: a mise pack names the file that shows the app exists, such as mix.exs")
    else:
        out += [f"{where}.{key}: only a mise pack has it" for key in ("tools", "manifest") if key in value]
    if value.get("name") == "flutter":
        if not (isinstance(value.get("commit"), str) and re.fullmatch(r"[0-9a-f]{40}", value["commit"])):
            out.append(f"{where}.commit: a flutter pack needs the full commit SHA of its floor tag, so CI checks the clone")
    elif "commit" in value:
        out.append(f"{where}.commit: only a flutter pack has it")
    if value.get("name") == "node-pnpm":
        if not (isinstance(value.get("pnpm"), str) and VERSION.fullmatch(value["pnpm"])):
            out.append(f"{where}.pnpm: a node-pnpm pack needs the exact pnpm version, such as '10.0.0'")
    elif "pnpm" in value:
        out.append(f"{where}.pnpm: only a node-pnpm pack has it")
    if "name" in value and value["name"] not in TOOLCHAINS:
        out.append(f"{where}.name: must be one of {', '.join(TOOLCHAINS)}")
    if "floor" in value:
        floor = value["floor"]
        if not (isinstance(floor, list) and floor and all(isinstance(v, str) and VERSION.fullmatch(v) for v in floor)):
            out.append(f"{where}.floor: must be a non-empty list of quoted versions such as '3.11'")
    if "check" in value:
        _argv(value["check"], f"{where}.check", out)


def _extras(value, where: str, generator: bool, out: list[str]) -> None:
    """`create.extras`: commands run after `after` only when the answers match `when` (an expression of
    conditions.py, over the answers and pack.id), such as the database driver D3 asks for."""
    if not generator:
        out.append(f"{where}: only a generator pack runs commands")
        return
    if not isinstance(value, list) or not value:
        out.append(f"{where}: must be a non-empty list of {{when, run}}")
        return
    for i, item in enumerate(value):
        at = f"{where}[{i}]"
        if not _keys(item, at, ("when", "run"), (), out) or not {"when", "run"} <= item.keys():
            continue
        try:
            evaluate(item["when"], {})
        except ValueError as e:
            out.append(f"{at}.when: {e}")
        argvs = item["run"]
        if not isinstance(argvs, list) or not argvs or not all(isinstance(a, list) for a in argvs):
            out.append(f"{at}.run: must be a non-empty list of argv lists")
            continue
        for j, argv in enumerate(argvs):
            _argv(argv, f"{at}.run[{j}]", out, placeholder=False)


def extra_commands(pack: dict, answers: dict) -> list[list[str]]:
    """The `create.extras` commands whose `when` the answers (question id -> answer entry) meet, in order."""
    values = {**answers, "pack.id": pack["id"]}
    return [argv for item in pack["create"].get("extras", []) if evaluate(item["when"], values) for argv in item["run"]]


def _edits(value, where: str, generator: bool, out: list[str]) -> None:
    """`create.edits`: text replacements in files the generator wrote, for a setting no generator flag reaches (Android's
    minSdk). Plain data, not commands, so no shell and no third-party program is involved."""
    if not generator:
        out.append(f"{where}: only a generator pack has generated files to edit")
        return
    if not isinstance(value, list) or not value:
        out.append(f"{where}: must be a non-empty list of {{file, find, replace}}")
        return
    for i, item in enumerate(value):
        at = f"{where}[{i}]"
        if not _keys(item, at, ("file", "find", "replace"), ("when",), out):
            continue
        rel = item.get("file")
        if "file" in item and not (
            isinstance(rel, str) and SAFE.fullmatch(rel) and not rel.startswith("/") and not {"", ".", ".."} & set(rel.split("/"))
        ):
            out.append(f"{at}.file: must be a path inside the generated project")
        if "find" in item and not (isinstance(item["find"], str) and item["find"]):
            out.append(f"{at}.find: must be non-empty text")
        if "replace" in item and not isinstance(item["replace"], str):
            out.append(f"{at}.replace: must be text")
        if "when" in item:
            try:
                evaluate(item["when"] if isinstance(item["when"], str) else "", {})
            except ValueError as e:
                out.append(f"{at}.when: {e}")


def fixed_choices(pack: dict) -> list[str]:
    """What the pack sets whatever the answers say (ADR 0040), to hold against the requirements before approval: its
    health check, from `health`, then its own `fixed` lines (a readiness route, a folder layout)."""
    out = []
    if isinstance(pack.get("health"), dict):
        out.append(f"Health check: GET {pack['health']['path']} on port {pack['health']['port']}")
    return out + list(pack.get("fixed") or [])


def chosen_edits(pack: dict, answers: dict) -> list[dict]:
    """The `create.edits` without `when`, or whose `when` the answers meet, in order."""
    values = {**answers, "pack.id": pack["id"]}
    return [e for e in pack["create"].get("edits", []) if "when" not in e or evaluate(e["when"], values)]


def _create(value, where: str, out: list[str], pinned_by_toolchain: bool = False) -> None:
    if not _keys(value, where, ("kind",), ("run", "after", "extras", "edits", "drop", "cwd", "starter", "seed"), out):
        return
    kind = value.get("kind")
    if kind not in KINDS:
        out.append(f"{where}.kind: must be one of {', '.join(KINDS)}")
        return
    generator = kind == "generator"
    drop = value.get("drop", [])
    if not isinstance(drop, list) or not all(isinstance(g, str) and g for g in drop):
        out.append(f"{where}.drop: must be a list of globs")
        drop = []
    if generator:
        out += [f"{where}.drop: a generator pack must drop {g}" for g in DROP_ALWAYS if g not in drop]
        if "run" not in value:
            out.append(f"{where}.run: a generator pack needs it")
    if "starter" in value:
        starter = value["starter"]
        if kind != "template":
            out.append(f"{where}.starter: only a template pack has a starter")
        elif not (isinstance(starter, list) and starter and all(isinstance(g, str) and g for g in starter)):
            out.append(f"{where}.starter: must be a non-empty list of globs")
    if "seed" in value:  # files/ entries copied into the project before `after` runs (#101)
        seed = value["seed"]
        if not generator:
            out.append(f"{where}.seed: only a generator pack runs commands")
        elif not (isinstance(seed, list) and seed and all(isinstance(s, str) for s in seed)):
            out.append(f"{where}.seed: must be a non-empty list of paths in files/")
        else:
            out += [
                f"{where}.seed: unsafe path {s!r}"
                for s in seed
                if not SAFE.fullmatch(s) or s.startswith("/") or ".." in s.split("/") or s.endswith(".tmpl")
            ]
    if "cwd" in value:
        if not generator:
            out.append(f"{where}.cwd: only a generator pack runs commands")
        elif value["cwd"] not in CWDS:
            out.append(f"{where}.cwd: must be one of {', '.join(CWDS)}")
    if "extras" in value:
        _extras(value["extras"], f"{where}.extras", generator, out)
    if "edits" in value:
        _edits(value["edits"], f"{where}.edits", generator, out)
    for key in ("run", "after"):
        if key not in value:
            continue
        argvs = value[key]
        if not generator:
            out.append(f"{where}.{key}: only a generator pack runs commands")
        elif not isinstance(argvs, list) or not argvs or not all(isinstance(a, list) for a in argvs):
            out.append(f"{where}.{key}: must be a non-empty list of argv lists")
        else:
            for i, argv in enumerate(argvs):
                _argv(argv, f"{where}.{key}[{i}]", out, placeholder=key == "run")
                # a Flutter generator is the SDK itself (`flutter create`): toolchain.floor pins it
                if key == "run" and not pinned_by_toolchain and not any(isinstance(e, str) and PINNED.search(e) for e in argv):
                    out.append(f"{where}.run[{i}]: must pin a version (==1.0, @1.0, _1.0, --version=1.0 or bootVersion=1.0)")


def _when(value, where: str, out: list[str]) -> None:
    """`when`: the answers that pick this pack over the pack without `when` that serves the same option (pack_for),
    such as D1 = Kotlin for a Kotlin Spring Boot pack. An expression of conditions.py over question ids only: the
    pack is not chosen yet, so there is no `pack.<name>` to read."""
    if not (isinstance(value, str) and value.strip()):
        out.append(f"{where}: must be a condition such as 'D1 = Kotlin'")
        return
    try:
        groups = parse(value)
    except ValueError as e:
        out.append(f"{where}: {e}")
        return
    if value.strip() in ("always", "never"):
        out.append(f"{where}: must name an answer; leave it out to serve the option whatever the answers")
    out += [f"{where}: {q} is a pack value; name a question id" for g in groups for q, _, _ in g if q.startswith("pack.")]


def _port_arg(value, where: str, out: list[str]) -> None:
    """An argv list that says how to pass the port; checked with a number in place of `{port}`."""
    if not isinstance(value, list) or not value:
        _argv(value, where, out)
        return
    _argv([e.replace(PORT, "1") if isinstance(e, str) else e for e in value], where, out)
    if not any(isinstance(e, str) and PORT in e for e in value):
        out.append(f"{where}: one element must contain {PORT}")


def _package_manager(pack: dict, who: str, out: list[str]) -> None:
    """A node-pnpm generator pack writes `toolchain.pnpm` into package.json, so CI and corepack agree."""
    toolchain, create = pack.get("toolchain"), pack.get("create")
    if not (isinstance(toolchain, dict) and isinstance(create, dict)):
        return
    if toolchain.get("name") != "node-pnpm" or create.get("kind") != "generator" or not toolchain.get("pnpm"):
        return
    argv = ["npm", "pkg", "set", f"packageManager=pnpm@{toolchain['pnpm']}"]
    after = create.get("after")
    if not (isinstance(after, list) and argv in after):
        out.append(f"{who}: create.after: must run `{shlex.join(argv)}` (the version in toolchain.pnpm)")


PACK_ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def pack_problems(pack: dict, options: set[str] | None) -> list[str]:
    """Every reason `pack` is invalid; [] when it is fine.

    `options` are the option texts `matches` may name (D2, C2 and E2); None skips that check.
    """
    out: list[str] = []
    if not isinstance(pack, dict):
        return ["pack.yaml: must be a mapping"]
    who = pack.get("id") if isinstance(pack.get("id"), str) else "pack"
    _keys(pack, who, TOP_KEYS, OPTIONAL_TOP_KEYS, out)
    if "id" in pack and not (isinstance(pack["id"], str) and pack["id"]):
        out.append(f"{who}: id must be a non-empty string")
    elif "id" in pack and not PACK_ID.fullmatch(pack["id"]):  # it goes into Makefile and CI text
        out.append("id must be lower-case letters, digits and single dashes")
    if "matches" in pack:
        matches = pack["matches"]
        if not (isinstance(matches, list) and matches and all(isinstance(m, str) for m in matches)):
            out.append(f"{who}: matches must be a non-empty list of option texts")
        elif any(not m.isprintable() for m in matches):
            out.append(f"{who}: matches must be one line of text each")
        elif options is not None:
            out += [f"{who}: matches {m!r} is not an option of D2, C2, E2 or F1" for m in matches if m not in options]
    if "when" in pack:
        _when(pack["when"], f"{who}: when", out)
    if "toolchain" in pack:
        _toolchain(pack["toolchain"], f"{who}: toolchain", out)
    if "create" in pack:
        toolchain = pack.get("toolchain")
        _create(pack["create"], f"{who}: create", out, isinstance(toolchain, dict) and toolchain.get("name") == "flutter")
    _package_manager(pack, who, out)
    if "commands" in pack and _keys(pack["commands"], f"{who}: commands", (), COMMANDS, out):
        for name, argv in pack["commands"].items():
            _argv(argv, f"{who}: commands.{name}", out)
    if "health" in pack and _keys(pack["health"], f"{who}: health", ("path", "port"), ("port_arg",), out):
        health = pack["health"]
        path, port = health.get("path"), health.get("port")
        if "path" in health and not (isinstance(path, str) and path.startswith("/") and SAFE.fullmatch(path)):
            out.append(f"{who}: health.path: must be a URL path starting with /")
        if "port" in health and not (type(port) is int and 0 < port < 65536):
            out.append(f"{who}: health.port: must be a port number")
        if "port_arg" in health:
            _port_arg(health["port_arg"], f"{who}: health.port_arg", out)
    if "fixed" in pack:  # ADR 0040: what the pack sets whatever the answers say, one line each
        fixed = pack["fixed"]
        if not (isinstance(fixed, list) and fixed and all(isinstance(f, str) and f.strip() and "\n" not in f for f in fixed)):
            out.append(f"{who}: fixed: must be a non-empty list of one-line strings")
    if "bundle" in pack:
        bundle = pack["bundle"]
        # the folder the browser's JavaScript is built into, relative to the app; no `..`, no absolute path
        if not (
            isinstance(bundle, str) and bundle and not bundle.startswith("/") and SAFE.fullmatch(bundle) and ".." not in bundle.split("/")
        ):
            out.append(f"{who}: bundle: must be a relative folder such as dist/assets")
    # config_check: the starter's file that reads every setting at startup and refuses bad values (#106);
    # contract: its committed OpenAPI document (#166); seed_file: where its seed code goes (#159). The docs name them.
    for key, example in FILE_KEYS.items():
        if key in pack:
            path = pack[key]
            if not (isinstance(path, str) and path and not path.startswith("/") and SAFE.fullmatch(path) and ".." not in path.split("/")):
                out.append(f"{who}: {key}: must be a relative file such as {example}")
    if "admin" in pack:
        # #99: the admin page and the command that creates its first user, for the README's run steps
        admin = pack["admin"]
        if not (isinstance(admin, dict) and {"path", "create"} <= set(admin) <= {"path", "create", "when"}):
            out.append(f"{who}: admin: needs path and create, and may have when")
        else:
            if not (isinstance(admin["path"], str) and admin["path"].startswith("/") and SAFE.fullmatch(admin["path"])):
                out.append(f"{who}: admin: path must start with /, such as /admin/")
            _argv(admin["create"], f"{who}: admin: create", out)
            if "when" in admin:
                _when(admin["when"], f"{who}: admin: when", out)
    if "secrets" in pack:
        # #99: a value the app needs locally, and the command that writes it into the app's settings file
        secrets = pack["secrets"]
        if not (isinstance(secrets, list) and secrets):
            out.append(f"{who}: secrets: must be a non-empty list")
        else:
            for i, secret in enumerate(secrets):
                if not (isinstance(secret, dict) and set(secret) == {"name", "command"}):
                    out.append(f"{who}: secrets[{i}]: needs exactly name and command")
                    continue
                if not (isinstance(secret["name"], str) and ENV_NAME.fullmatch(secret["name"])):
                    out.append(f"{who}: secrets[{i}]: name must be an environment variable name")
                _argv(secret["command"], f"{who}: secrets[{i}]: command", out)
    if "coverage" in pack:
        _coverage(pack["coverage"], f"{who}: coverage", out)
    if "compose" in pack:
        _compose(pack["compose"], f"{who}: compose", out)
    return out


IMAGE = re.compile(r"[a-z0-9][a-z0-9./_-]*:[A-Za-z0-9._-]+@sha256:[0-9a-f]{64}")
CACHE_PATH = re.compile(r"/[A-Za-z0-9._/-]+")


def _compose(value, where: str, out: list[str]) -> None:
    """`compose`: how the app runs in the generated docker-compose.yml during development (ADR 0023).

    - `image`: the toolchain image the dev container runs, pinned by digest (scripts/pin-base-images.py).
    - `cache`: paths inside the container kept in named volumes (dependencies, build output), so the bind-mounted
      source never mixes with the container's packages.
    - `dev`: the dev server, listening on 0.0.0.0 inside the container; it runs after the pack's `install` and
      `migrate`, so `make up` alone gives a migrated app with live reload.
    - `migrate`: the command that applies migrations, run in the container.
    - `prepare`: commands run first, for a tool the image lacks (pnpm in a node image, air in a Go image).
    - `env`: set on top of the app's .env (local use only: never secrets).
    - `healthcheck`: a command run in the container that exits 0 once the app answers (on /healthz).
    - `workers`: other processes of the same app (a job worker, a scheduler, a job dashboard), each
      `{name, when, command, port?}`, started when the answers meet `when` (conditions.py). They run in the dev
      container image on the same source after the app is healthy, so its install is done; they need `healthcheck`."""
    if not _keys(value, where, (), ("env", "migrate", "image", "cache", "dev", "prepare", "healthcheck", "workers"), out):
        return
    if "healthcheck" in value:
        _argv(value["healthcheck"], f"{where}.healthcheck", out)
    workers = value.get("workers", [])
    if workers and not ("image" in value and "healthcheck" in value):
        out.append(f"{where}.workers: need image and healthcheck")
    if not isinstance(workers, list):
        out.append(f"{where}.workers: must be a list of {{name, when, command, port?}}")
        workers = []
    for i, w in enumerate(workers):
        at = f"{where}.workers[{i}]"
        if not _keys(w, at, ("name", "when", "command"), ("port",), out):
            continue
        if not (isinstance(w["name"], str) and re.fullmatch(r"[a-z][a-z0-9-]*", w["name"])):
            out.append(f"{at}.name: lower-case letters, digits and -")
        try:
            evaluate(w["when"], {})
        except Exception as e:  # noqa: BLE001 (any parse error is a pack error)
            out.append(f"{at}.when: {e}")
        _argv(w["command"], f"{at}.command", out)
        if "port" in w and not (isinstance(w["port"], int) and 1024 <= w["port"] <= 65535):
            out.append(f"{at}.port: a number from 1024 to 65535")
    prepare = value.get("prepare", [])
    if not isinstance(prepare, list):
        out.append(f"{where}.prepare: must be a list of commands")
    else:
        for i, argv in enumerate(prepare):
            _argv(argv, f"{where}.prepare[{i}]", out)
    if "image" in value and not (isinstance(value["image"], str) and IMAGE.fullmatch(value["image"])):
        out.append(f"{where}.image: must be name:tag@sha256:<digest>")
    cache = value.get("cache", [])
    if not isinstance(cache, list) or not all(isinstance(c, str) and CACHE_PATH.fullmatch(c) for c in cache):
        out.append(f"{where}.cache: must be a list of absolute paths")
    if "dev" in value:
        _argv(value["dev"], f"{where}.dev", out)
    if ("dev" in value) != ("image" in value):
        out.append(f"{where}: dev and image go together")
    env = value.get("env", {})
    if not isinstance(env, dict) or not all(
        isinstance(k, str) and ENV_NAME.fullmatch(k) and isinstance(v, str) and SAFE.fullmatch(v) for k, v in env.items()
    ):
        out.append(f"{where}.env: must map variable names to plain values")
    if "migrate" in value:
        _argv(value["migrate"], f"{where}.migrate", out)


# Infrastructure is validated, never applied (ADR 0047): what a project's pack may not do with these tools
CLOUD_TOOLS = set("pulumi cdk aws-cdk cdktf terraform tofu terragrunt sst sam serverless sls azd az gcloud aws kubectl helm".split())
APPLIES = set("apply up update deploy destroy bootstrap import refresh watch create delete install -auto-approve --auto-approve".split())

API_CHANGES = ("create-", "update-", "delete-", "put-")  # `aws cloudformation create-stack`
SCRIPTS = {"apply", "up", "deploy", "destroy", "bootstrap"}
RUNNERS = {"run", "run-script", "npm", "pnpm", "yarn", "bun"}  # `pnpm up` only updates packages


def _applies(value) -> list[str]:
    """The commands anywhere in `value` that would change a cloud account: a cloud tool with an applying verb, or a
    package script named after one. A script that hides it behind another name cannot be seen here."""
    if isinstance(value, dict):
        return [c for v in value.values() for c in _applies(v)]
    if not isinstance(value, list):
        return []
    if not all(isinstance(e, str) for e in value):
        return [c for v in value for c in _applies(v)]
    words = [w for e in value for w in e.split()]
    tools = [re.split(r"@|==", w.rsplit("/", 1)[-1])[0] for w in words]
    first = next((i for i, w in enumerate(tools) if w in CLOUD_TOOLS), len(words))
    # `pnpm add aws-cdk@2` installs the tool: only what follows the tool's name is its verb
    applies = any(w in APPLIES or w.startswith(API_CHANGES) for w in words[first + 1 :])
    names = [w for w in words if not w.startswith("-")]  # `npm run -s deploy` and `yarn deploy` run a script too
    script = any(a in RUNNERS and b in SCRIPTS and (a, b) != ("pnpm", "up") for a, b in zip(names, names[1:], strict=False))
    return [" ".join(value)] if applies or script else []


def project_pack_problems(pack: dict, folder: Path) -> list[str]:
    """What a pack made for one project may not hold. Its workspace can come from someone else, and the preview reads it
    before the person agrees to anything."""
    out = []
    toolchain = pack.get("toolchain") if isinstance(pack.get("toolchain"), dict) else {}
    want = VERSION_CHECKS.get(str(toolchain.get("name")))
    if want is None:
        out.append("toolchain.name: not one a project's pack can use")
    elif toolchain.get("check") != want:
        out.append(f"toolchain.check: must be [{', '.join(want)}]")
    for name, value in pack.items():  # every field: coverage, secrets and others hold commands too
        out += [f"{name}: `{c}` would change a cloud account; a person does that" for c in _applies(value)]
    files = folder / "files"
    for f in sorted(files.rglob("*")):
        rel = f.relative_to(files)
        parts = [p.rstrip(" .").casefold() for p in rel.parts]
        name = parts[-1].removesuffix(".tmpl")
        if UNSAFE_PARTS & {*parts, name} or name in NAME_DROP or set(PROTECTED_FOLDERS) & set(parts):
            out.append(f"files/{rel.as_posix()}: a project's pack may not write this")
    return out


def load_packs(root: Path, options: set[str] | None = None, project: bool = False) -> dict[str, dict]:
    """Every pack under `root`, the folder that holds the pack folders (the repo's `stack-packs/`).

    Returns id to Pack.
    Pass `options` (D2 and C2 option texts) to check `matches` against them. `project`: these are packs made for one
    project (ADR 0047), which may use the generic mise toolchain.
    Raises PackError listing every problem in every pack.
    """
    root = Path(root)
    if not root.is_dir():
        raise PackError([f"{root}: not a folder"])
    found: dict[str, dict] = {}
    served: dict[str, str] = {}
    problems: list[str] = []
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        where = f"{folder.name}/pack.yaml"
        # A workspace can come from someone else: a link could copy a private file of this machine into the repo.
        if project and (links := [p for p in (folder, *folder.rglob("*")) if p.is_symlink()]):
            problems += [f"{p.relative_to(root)}: is a symlink; a project's pack must hold real files" for p in links]
            continue
        try:
            pack = yaml.safe_load((folder / "pack.yaml").read_text())
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
            problems.append(f"{where}: cannot read: {e}")
            continue
        if not isinstance(pack, dict):
            problems.append(f"{where}: must be a mapping")
            continue
        own = pack_problems(pack, options)
        if not project and isinstance(pack.get("toolchain"), dict) and pack["toolchain"].get("name") == "mise":
            own.append("toolchain.name: mise is only for a pack made for one project")
        if project:
            own += project_pack_problems(pack, folder)
        if pack.get("id") != folder.name:
            own.append(f"id {pack.get('id')!r} must equal the folder name")
        problems += [f"{where}: {p}" for p in own]
        if own:
            continue
        # One pack without `when` per option; packs with `when` may serve it too (pack_for tries them first).
        for match in pack["matches"] if "when" not in pack else []:
            if match in served:
                problems.append(f"{where}: {match!r} is already served by {served[match]}")
            served[match] = folder.name
        found[folder.name] = Pack(pack, folder)
        found[folder.name].project = project
    for name, pack in found.items():
        if "when" in pack and not any(m in served for m in pack["matches"]):
            problems.append(f"{name}/pack.yaml: when: no pack without `when` serves {', '.join(map(repr, pack['matches']))}")
    if problems:
        raise PackError(problems)
    return found


def pack_for(stack: str, packs: dict, answers: dict | None = None) -> dict | None:
    """The pack for `stack`, the exact option text; None when no pack's `matches` holds it.

    Among the packs that hold it, the first (by id) whose `when` the answers (question id -> answer entry) meet wins;
    else the one without `when`. Without answers, only that one can win. A renamed option an older profile still
    holds (questionnaire.RENAMED_OPTIONS) is read as its new text."""
    from questionnaire import RENAMED_OPTIONS  # here, not at the top: questionnaire is the heavier module

    stack = next((names[stack] for names in RENAMED_OPTIONS.values() if stack in names), stack)
    serving = [p for _, p in sorted(packs.items()) if stack in p["matches"]]
    picked = [p for p in serving if "when" in p and evaluate(p["when"], answers or {})]
    return next(iter(picked or [p for p in serving if "when" not in p]), None)


def command(pack: dict, name: str) -> str:
    """The pack's command `name` as one shell-safe line; "" when the pack does not set it.

    Raises ValueError for a name that is not one of COMMANDS.
    """
    if name not in COMMANDS:
        raise ValueError(f"unknown command {name!r}; must be one of {', '.join(COMMANDS)}")
    return shlex.join(pack["commands"].get(name, []))


def pack_values(pack: dict) -> dict[str, str]:
    """The `pack.<name>` values templates see for a valid pack. A command the pack does not set is absent."""
    values = {
        "pack.id": pack["id"],
        "pack.toolchain": pack["toolchain"]["name"],
        "pack.image": "yes" if "health" in pack else "no",
    }
    if "health" in pack:
        values["pack.health_path"] = pack["health"]["path"]
        values["pack.health_port"] = str(pack["health"]["port"])
    toolchain = pack["toolchain"]["name"]
    if toolchain in FLOOR_VALUES:
        values[f"pack.{FLOOR_VALUES[toolchain]}"] = pack["toolchain"]["floor"][0]
    if toolchain == "node-pnpm":
        values["pack.pnpm_version"] = pack["toolchain"]["pnpm"]
    if toolchain == "mise":
        from setup_files import MISE_VERSION  # here, not at the top: setup_files imports this module

        values["pack.mise_version"] = MISE_VERSION
        asdf = {"node": "nodejs", "go": "golang"}  # asdf's name where it differs; mise reads both
        tools = pack["toolchain"]["tools"].items()
        values["pack.tool_versions"] = "\n".join(f"{asdf.get(name, name)} {version}" for name, version in tools)
    if toolchain == "flutter":
        values["pack.flutter_commit"] = pack["toolchain"]["commit"]
    if "bundle" in pack:
        values["pack.bundle_dir"] = pack["bundle"]
    values.update({f"pack.{key}": pack[key] for key in FILE_KEYS if key in pack})
    values.update({f"pack.{n}": command(pack, n) for n in COMMANDS if pack["commands"].get(n)})
    return values


COVERAGE_TARGETS = Path(__file__).resolve().parents[3] / "data" / "coverage-targets.yaml"


def load_coverage_targets(path: Path = COVERAGE_TARGETS) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def coverage_plan(pack: dict, kind: str, answers: dict, targets: dict) -> dict | None:
    """The repo's coverage gate, as `.buildstrata/coverage.json` holds it; None when there is none.

    There is one when CI runs the unit tests (N2 includes "Unit tests"), the answer that sets the target for a repo of
    this `kind` (data/coverage-targets.yaml) names a percentage, and the pack can measure coverage. `answers` maps
    question ids to answer entries."""
    jobs = (answers.get("N2") or {}).get("value") or []
    if not any("unit tests" in str(job).lower() for job in (jobs if isinstance(jobs, list) else [jobs])):
        return None
    question = targets["kinds"].get(kind)
    answer = (answers.get(question) or {}).get("value") if question else None
    target = targets["targets"].get(question, {}).get(answer) if answer else None
    cov = pack.get("coverage")
    if not (target and cov):
        return None
    return {
        "question": question,
        "answer": answer,
        "min": target["min"],
        "scope": target["scope"],
        "report": cov["report"],
        "format": cov["format"],
        "prefix": cov.get("prefix", ""),
        "all": list(cov["all"]),
        "logic": list(cov["logic"]),
        "exclude": list(cov.get("exclude", [])),
    }


def coverage_values(pack: dict, plan: dict | None) -> dict[str, str]:
    """The `pack.coverage*` template values for a repo whose gate is `plan` (none when it has no gate)."""
    if not plan:
        return {}
    scope = plan[plan["scope"]]
    values = {
        "pack.coverage": shlex.join(pack["coverage"]["run"]),
        "pack.coverage_min": f"{plan['min']:g}",
        "pack.coverage_scope": ", ".join(f"`{g}`" for g in scope),
        "pack.coverage_report": plan["report"],
    }
    if plan["scope"] == "logic":
        values["pack.coverage_logic"] = "yes"
    return values


def coverage_wanted(kind: str, answers: dict, targets: dict) -> bool:
    """True when the answer for a repo of this `kind` asks for a coverage percentage."""
    question = targets["kinds"].get(kind)
    answer = (answers.get(question) or {}).get("value") if question else None
    return bool(answer and targets["targets"].get(question, {}).get(answer))
