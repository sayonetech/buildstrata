"""The answers' block of a generated `.env.example` (D17, #55; ADR 0016).

A pack's `.env.example` lists what its starter reads. `answer_block` adds, under it, the variables the project's
answers imply, from `data/env-vars.yaml`: for a backend part the server side, for a part whose pack builds a browser
bundle the browser side, with the bundler's prefix. A name the starter already writes, or an earlier group wrote,
is skipped. The block is a list of agreed names, not code: nothing reads them until the code that needs them exists.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from conditions import evaluate

ENV_VARS = Path(__file__).resolve().parents[3] / "data" / "env-vars.yaml"
PUBLIC_PREFIX = {
    "nextjs": "NEXT_PUBLIC_",
    "react-vite": "VITE_",
    "vue-vite": "VITE_",
    "sveltekit": "PUBLIC_",
    "nuxt": "NUXT_PUBLIC_",
}  # packs whose part builds a browser bundle
SIDES = {"server", "browser"}
SOURCES = {"sdk", "docs", "ours"}
FIELD = re.compile(r"\{([a-z_]+)\}")
NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
HEADER = """\

# ---- From your answers ----
# The services you picked in the questionnaire. The starter reads some of them already (the database, for one); the
# rest are here so that the code that needs them uses these names. Local services point at their usual local port;
# hosted ones are empty.
"""


def load_groups(path: Path = ENV_VARS) -> list[dict]:
    """The groups of `data/env-vars.yaml`, checked; ValueError names the first bad one."""
    groups = yaml.safe_load(path.read_text(encoding="utf-8"))["groups"]
    for i, g in enumerate(groups):
        where = f"{path.name} group {i + 1}"
        if g.get("side") not in SIDES or g.get("source") not in SOURCES or g.get("part", "web") != "web":
            raise ValueError(f"{where}: side must be one of {sorted(SIDES)}, source one of {sorted(SOURCES)}, part only web")
        if not g.get("vars") or not g.get("comment") or not g.get("when"):
            raise ValueError(f"{where}: needs when, comment and vars")
        evaluate(g["when"], {})  # a bad expression fails here, not on some project's answers
        for v in g["vars"]:
            name = v.partition("=")[0].replace("{public}", "")
            if "=" not in v or not NAME.match(name) or ("{public}" in v) != (g["side"] == "browser"):
                raise ValueError(f"{where}: {v!r} is not NAME=value, or {{public}} does not match side {g['side']}")
    return groups


def assigned(text: str) -> list[str]:
    """The names a `.env.example` text assigns, in order."""
    return [line.partition("=")[0] for line in text.splitlines() if line and not line.startswith("#") and "=" in line]


def answer_block(existing: str, kind: str, pack: dict, answers: dict, fields: dict[str, str], groups: list[dict]) -> str:
    """The lines to add under `existing` (the starter's `.env.example`) for one part; "" when none apply.

    `kind` is the part (backend or web), `pack` its stack pack, `answers` the confirmed answers, `fields` the values of
    {slug}, {db}, {api_port} and {web_port} (a missing one drops the variable that needs it)."""
    public = PUBLIC_PREFIX.get(pack["id"])
    values = {**answers, "pack.id": pack["id"]}
    seen = set(assigned(existing))
    out = []
    for g in groups:
        if g["side"] == "server" and kind != "backend":
            continue
        if g["side"] == "browser" and (public is None or (g.get("part") == "web" and kind != "web")):
            continue
        if not evaluate(g["when"], values):
            continue
        lines = []
        for v in g["vars"]:
            line = v.replace("{public}", public or "")
            if any(f not in fields for f in FIELD.findall(line)):
                continue
            line = FIELD.sub(lambda m: fields[m.group(1)], line)
            name = line.partition("=")[0]
            if name not in seen:
                seen.add(name)
                lines.append(line)
        if lines:
            out.append(f"# {g['comment']}\n" + "".join(f"{line}\n" for line in lines))
    return HEADER + "\n".join(out) if out else ""


def db_name(slug: str) -> str:
    """The project slug as a database, user and password name."""
    return re.sub(r"[^a-z0-9_]", "_", slug.lower()) or "app"
