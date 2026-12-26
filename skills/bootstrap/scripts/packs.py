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

TOP_KEYS = ("id", "matches", "toolchain", "create", "commands", "health")
TOOLCHAINS = ("python-uv", "node-pnpm", "ruby-bundler", "java-maven", "go", "rust-cargo")
# toolchains whose first floor entry templates may read, and the value name it gets
FLOOR_VALUES = {
    "python-uv": "python_version",
    "node-pnpm": "node_version",
    "ruby-bundler": "ruby_version",
    "java-maven": "java_version",
    "go": "go_version",
    "rust-cargo": "rust_version",
}
KINDS = ("generator", "template", "none")
COMMANDS = ("install", "dev", "build", "test", "lint", "format", "typecheck", "migrate", "e2e")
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
    "health_path",
    "health_port",
) + COMMANDS
DROP_ALWAYS = ("AGENTS.md", ".github/**", ".claude/**", "node_modules/**", ".venv/**")
NAME = "{name}"  # the project name; only as a whole element of create.run
PORT = "{port}"  # the port number; only in health.port_arg, as a whole element or part of one
CWDS = ("parent", "project")
SAFE = re.compile(r"[A-Za-z0-9_./:=@+,%-]+")
PINNED = re.compile(r"==|@\d|_\d|^(--version|bootVersion)=\d")
VERSION = re.compile(r"\d+(\.\d+)*")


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


def _keys(value, where: str, required: tuple, optional: tuple, out: list[str]) -> bool:
    """True when `value` is a mapping; reports missing and unknown keys."""
    if not isinstance(value, dict):
        out.append(f"{where}: must be a mapping")
        return False
    out += [f"{where}: missing {k}" for k in required if k not in value]
    out += [f"{where}: unknown key {k}" for k in value if k not in required + optional]
    return True


def _argv(value, where: str, out: list[str], placeholder: bool = False) -> None:
    if not isinstance(value, list) or not value:
        out.append(f"{where}: must be a non-empty argv list")
        return
    for element in value:
        if placeholder and element == NAME:
            continue
        if not isinstance(element, str) or not SAFE.fullmatch(element):
            out.append(f"{where}: unsafe argv element {element!r}")


def _toolchain(value, where: str, out: list[str]) -> None:
    if not _keys(value, where, ("name", "floor", "check"), ("pnpm",), out):
        return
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


def _create(value, where: str, out: list[str]) -> None:
    if not _keys(value, where, ("kind",), ("run", "after", "drop", "cwd", "starter"), out):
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
    if "cwd" in value:
        if not generator:
            out.append(f"{where}.cwd: only a generator pack runs commands")
        elif value["cwd"] not in CWDS:
            out.append(f"{where}.cwd: must be one of {', '.join(CWDS)}")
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
                if key == "run" and not any(isinstance(e, str) and PINNED.search(e) for e in argv):
                    out.append(f"{where}.run[{i}]: must pin a version (==1.0, @1.0, _1.0, --version=1.0 or bootVersion=1.0)")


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


def pack_problems(pack: dict, options: set[str] | None) -> list[str]:
    """Every reason `pack` is invalid; [] when it is fine.

    `options` are the option texts `matches` may name (D2 and C2); None skips that check.
    """
    out: list[str] = []
    if not isinstance(pack, dict):
        return ["pack.yaml: must be a mapping"]
    who = pack.get("id") if isinstance(pack.get("id"), str) else "pack"
    _keys(pack, who, TOP_KEYS, (), out)
    if "id" in pack and not (isinstance(pack["id"], str) and pack["id"]):
        out.append(f"{who}: id must be a non-empty string")
    if "matches" in pack:
        matches = pack["matches"]
        if not (isinstance(matches, list) and matches and all(isinstance(m, str) for m in matches)):
            out.append(f"{who}: matches must be a non-empty list of option texts")
        elif options is not None:
            out += [f"{who}: matches {m!r} is not a D2 or C2 option" for m in matches if m not in options]
    if "toolchain" in pack:
        _toolchain(pack["toolchain"], f"{who}: toolchain", out)
    if "create" in pack:
        _create(pack["create"], f"{who}: create", out)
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
    return out


def load_packs(root: Path, options: set[str] | None = None) -> dict[str, dict]:
    """Every pack under `root`, the folder that holds the pack folders (the repo's `stack-packs/`).

    Returns id to Pack.
    Pass `options` (D2 and C2 option texts) to check `matches` against them.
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
        try:
            pack = yaml.safe_load((folder / "pack.yaml").read_text())
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
            problems.append(f"{where}: cannot read: {e}")
            continue
        if not isinstance(pack, dict):
            problems.append(f"{where}: must be a mapping")
            continue
        own = pack_problems(pack, options)
        if pack.get("id") != folder.name:
            own.append(f"id {pack.get('id')!r} must equal the folder name")
        problems += [f"{where}: {p}" for p in own]
        if own:
            continue
        for match in pack["matches"]:
            if match in served:
                problems.append(f"{where}: {match!r} is already served by {served[match]}")
            served[match] = folder.name
        found[folder.name] = Pack(pack, folder)
    if problems:
        raise PackError(problems)
    return found


def pack_for(stack: str, packs: dict) -> dict | None:
    """The pack whose `matches` holds `stack`, the exact option text; None when there is none."""
    return next((p for p in packs.values() if stack in p["matches"]), None)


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
        "pack.health_path": pack["health"]["path"],
        "pack.health_port": str(pack["health"]["port"]),
    }
    toolchain = pack["toolchain"]["name"]
    if toolchain in FLOOR_VALUES:
        values[f"pack.{FLOOR_VALUES[toolchain]}"] = pack["toolchain"]["floor"][0]
    if toolchain == "node-pnpm":
        values["pack.pnpm_version"] = pack["toolchain"]["pnpm"]
    values.update({f"pack.{n}": command(pack, n) for n in COMMANDS if pack["commands"].get(n)})
    return values
