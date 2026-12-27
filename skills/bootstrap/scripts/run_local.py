"""Running a generated repo on a laptop (ADR 0023).

Three things, all from the stack packs and the answers, so the README, the Makefile and docker-compose.yml agree:

- `apps_make`: the root Makefile of a repo with several apps (`kind: apps`): one target per app and command
  (`backend-test`), and the repo-wide target that runs it in every app that has it (`test`).
- `compose_file`: `docker-compose.yml` when F10 is Docker Compose or F11 includes docker-compose: the backing
  services the answers need (database, cache, Mailpit; data/compose-services.yaml), and with F11's first option the
  apps too, each built from its own Dockerfile.
- `run_steps`: the README's "Run it locally", in the order a new teammate runs them.

Values go into templates as `pack.*` values; they are Makefile and Markdown text, built here because a template has
no loops.
"""

from __future__ import annotations

import re
from pathlib import Path

import env_example
import yaml
from conditions import evaluate
from packs import command

SERVICES = Path(__file__).resolve().parents[3] / "data" / "compose-services.yaml"
# what a part's dependency manifest is called, by toolchain: no manifest means the app was not created yet
MANIFESTS = {
    "python-uv": "pyproject.toml",
    "node-pnpm": "package.json",
    "ruby-bundler": "Gemfile",
    "java-maven": "pom.xml",
    "go": "go.mod",
    "rust-cargo": "Cargo.toml",
}
# repo-wide targets, in the order the Makefile lists them; dev runs every app at once
TARGETS = ("install", "dev", "test", "lint", "format", "typecheck", "build", "e2e", "migrate", "migration", "seed", "shell")
# what `make help` says for each repo-wide target
ABOUT = {
    "install": "Install every app's dependencies",
    "dev": "Run every app's dev server",
    "test": "Run every app's tests",
    "lint": "Lint every app",
    "format": "Format every app's code",
    "typecheck": "Type-check every app",
    "build": "Build every app for production",
    "e2e": "Run the end-to-end tests",
    "migrate": "Apply the database migrations",
    "migration": "Create a migration from model changes",
    "seed": "Load the seed data (safe to run twice)",
    "shell": "Open a shell with the backend loaded",
}
# a command that opens one app's interactive tool has no repo-wide form when several apps have it
SINGLE = {"shell"}
FULL_STACK = "Dockerfile per app"  # F11's first option, compared as a prefix: the apps run in Compose too
LOCALHOST = re.compile(r"(?<![\w.-])localhost(?![\w.-])")


def wants_compose(answers: dict) -> bool:
    value = lambda qid: (answers.get(qid) or {}).get("value")  # noqa: E731
    return value("F10") == "Docker Compose" or "docker-compose" in str(value("F11") or "")


def full_stack(answers: dict) -> bool:
    return str((answers.get("F11") or {}).get("value") or "").startswith(FULL_STACK)


def seeds(answers: dict) -> bool:
    return str((answers.get("F16") or {}).get("value") or "").startswith("Seed command")


def load_services(path: Path = SERVICES) -> list[dict]:
    services = yaml.safe_load(path.read_text(encoding="utf-8"))["services"]
    for s in services:
        evaluate(s["when"], {})  # a bad expression fails here, not on some project's answers
    return services


def services_for(answers: dict, services: list[dict]) -> list[dict]:
    """The backing services the answers need: the first match for each service name."""
    found: dict[str, dict] = {}
    for s in services:
        if s["name"] not in found and evaluate(s["when"], answers):
            found[s["name"]] = s
    return list(found.values())


def _make(text: str) -> str:
    return text.replace("$", "$$")


def _name(kind: str) -> str:
    return re.sub(r"[^a-z0-9-]", "-", kind)


# ---- Makefile ---------------------------------------------------------------------------------------------


def app_commands(pack: dict, answers: dict) -> dict[str, str]:
    """The pack's commands the root Makefile runs, by target name."""
    out = {t: command(pack, t) for t in TARGETS if pack["commands"].get(t)}
    if not seeds(answers):
        out.pop("seed", None)
    return out


def apps_make(served: list[tuple[dict, str]], answers: dict) -> tuple[str, str, str]:
    """(.PHONY names, `make setup` lines, targets) for a repo with several apps. Each app's commands run in its
    own folder; a repo-wide target runs every app that has that command."""
    by_target: dict[str, list[str]] = {}
    setup, blocks = [], []
    for pack, prefix in served:
        kind, folder = _name(prefix.split("/")[1]), prefix.rstrip("/")
        manifest = MANIFESTS.get(pack["toolchain"]["name"])
        if pack["commands"].get("install") and manifest:
            install = _make(command(pack, "install"))
            setup.append(
                f'\t@if [ -f {folder}/{manifest} ]; then echo "{folder}: {install}"; (cd {folder} && {install}); '
                f'else echo "{folder}: not created yet (no {manifest}): README.md, Run it locally, step 2"; fi'
            )
        lines = []
        for target, cmd in app_commands(pack, answers).items():
            by_target.setdefault(target, []).append(f"{kind}-{target}")
            lines.append(f"{kind}-{target}:\n\tcd {folder} && {_make(cmd)}")
        blocks.append(f"# {folder} ({pack['id']})\n" + "\n\n".join(lines))
    wide = []
    for target in TARGETS:
        names = by_target.get(target)
        if not names:
            continue
        about = ABOUT.get(target, target)
        if target == "dev" and len(names) > 1:  # dev servers never exit: run them side by side
            wide.append(f"dev: ## {about} at once (Ctrl-C stops them all)\n\t$(MAKE) -j{len(names)} --no-print-directory {' '.join(names)}")
        elif target in SINGLE and len(names) > 1:
            continue
        else:
            wide.append(f"{target}: {' '.join(names)} ## {about}")
    phony = sorted({n for names in by_target.values() for n in names} | set(by_target))
    return " ".join(phony), "\n".join(setup), "\n\n".join(blocks + wide)


def compose_make(answers: dict, services: list[dict]) -> tuple[str, str]:
    """(.PHONY names, targets) for docker-compose.yml: start the backing services, the whole stack, stop."""
    names = " ".join(s["name"] for s in services)
    out = []
    if names:
        out.append(
            f"services: ## Start {names} in Docker for make dev, and wait until they are ready\n\tdocker compose up -d --wait {names}"
        )
    if full_stack(answers):
        out.append("up: ## Run every app and service in containers, built from each app's Dockerfile\n\tdocker compose up --build")
    out.append("down: ## Stop the containers (their data is kept)\n\tdocker compose down")
    out.append("ps: ## Show the containers and whether they are healthy\n\tdocker compose ps")
    out.append("logs: ## Follow the containers' logs\n\tdocker compose logs -f")
    if any(s.get("volume") for s in services):
        out.append("reset: ## Stop the containers and delete their data, the database included\n\tdocker compose down -v")
    phony = [t.split(":", 1)[0] for t in out]
    return " ".join(phony), "\n\n".join(out)


# ---- docker-compose.yml -----------------------------------------------------------------------------------


def _fill(value: str, db: str) -> str:
    return value.replace("{db}", db)


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def app_env(kind: str, pack: dict, answers: dict, fields: dict, services: list[dict], groups: list[dict]) -> dict[str, str]:
    """What an app in Compose needs on top of its .env: the pack's local settings, and each variable that points at a
    backing service, with that service's name for localhost."""
    env = dict((pack.get("compose") or {}).get("env", {}))
    block = env_example.answer_block("", kind, pack, answers, fields, groups)
    values = dict(line.split("=", 1) for line in block.splitlines() if line and not line.startswith("#") and "=" in line)
    for s in services:
        for name in s.get("env_host", []):
            if name in values and LOCALHOST.search(values[name]):
                env[name] = LOCALHOST.sub(s["name"], values[name])
    return env


def compose_file(repo: dict, served: list[tuple[dict, str]], answers: dict, slug: str, services: list[dict]) -> str:
    """docker-compose.yml for this repo."""
    db = env_example.db_name(slug)
    groups = env_example.load_groups()
    fields = {"slug": slug, "db": db}
    out = [
        f"# {slug}: local services{' and apps' if full_stack(answers) else ''} (F10, F11, F12). Written by Buildstrata.",
        "# `make services` starts the services for apps you run with `make dev`;"
        + (" `make up` runs everything in containers." if full_stack(answers) else ""),
        "# Images are pinned by digest, like the Dockerfiles. Local use only: the passwords here are not secrets.",
        "services:",
    ]
    volumes = []
    for s in services:
        out.append(f"  {s['name']}:")
        out.append(f"    image: {s['image']}")
        if s["environment"]:
            out.append("    environment:")
            out += [f"      {k}: {_quote(_fill(v, db))}" for k, v in s["environment"].items()]
        out.append("    ports:")
        out += [f"      - {_quote(p)}" for p in s["ports"]]
        if s.get("volume"):
            volumes.append(f"{s['name']}-data")
            out.append("    volumes:")
            out.append(f"      - {s['name']}-data:{s['volume']}")
        test = ", ".join(_quote(_fill(a, db)) for a in s["healthcheck"])
        out += ["    healthcheck:", f"      test: [CMD, {test}]", "      interval: 5s", "      timeout: 5s", "      retries: 20"]
    if full_stack(answers):
        for pack, prefix in served:
            kind = prefix.split("/")[1] if prefix else repo["kind"]
            folder = prefix.rstrip("/") or "."
            name = _name(kind)
            port = pack["health"]["port"]
            out.append(f"  {name}:")
            out.append(f"    build: {folder}")
            out.append("    env_file:")
            out.append(f"      - path: {folder}/.env")
            out.append("        required: false")
            env = app_env(kind, pack, answers, fields, services, groups)
            if env:
                out.append("    environment:")
                out += [f"      {k}: {_quote(v)}" for k, v in sorted(env.items())]
            out.append("    ports:")
            out.append(f"      - {_quote(f'127.0.0.1:{port}:{port}')}")  # debug settings: this machine only
            if services and kind == "backend":
                out.append("    depends_on:")
                for s in services:
                    out += [f"      {s['name']}:", "        condition: service_healthy"]
    if volumes:
        out.append("volumes:")
        out += [f"  {v}:" for v in volumes]
    return "\n".join(out) + "\n"


# ---- README -----------------------------------------------------------------------------------------------


def run_steps(
    repo: dict,
    parts: list[tuple[str, str]],
    served: list[tuple[dict, str]],
    answers: dict,
    services: list[dict],
    compose: bool,
) -> str:
    """The README's "Run it locally" steps. `parts` is every (kind, prefix) of the repo, `served` those with a pack."""
    value = lambda qid: (answers.get(qid) or {}).get("value")  # noqa: E731
    stack_q = {"backend": "D2", "web": "C2", "mobile": "E2"}
    packs = {prefix: pack for pack, prefix in served}
    apps = repo["kind"] == "apps"
    steps = [
        "1. **Programs.** `make setup` checks for the programs below and stops with how to get any that are missing"
        " (`.buildstrata/tools.json` lists them)."
    ]
    create = []
    for kind, prefix in parts:
        folder = prefix.rstrip("/") or "this folder"
        stack = value(stack_q.get(kind, "")) or kind
        pack = packs.get(prefix)
        if pack is None:
            create.append(
                f"   - `{folder}` ({stack}): Buildstrata does not generate this stack yet, so the folder holds only its docs. Create it "
                f"in `{folder}` with the framework's own tool, then add its commands to the Makefile."
            )
        elif pack["create"]["kind"] == "generator":
            manifest = MANIFESTS.get(pack["toolchain"]["name"], "its dependency manifest")
            create.append(
                f"   - `{folder}` ({stack}): if there is no `{manifest}` there, the app was not created. Run "
                "`/buildstrata:bootstrap` again in the workspace folder (the one with the workspace's `project-profile.yaml`): "
                "it offers the project generator again; answer yes. Install what it says is missing first."
            )
    if create:
        steps.append("2. **Create the apps that are not there yet.**\n" + "\n".join(create))
    steps.append(
        f"{len(steps) + 1}. **Dependencies.** `make setup` installs each app's dependencies"
        + ("" if not apps else " (an app not created yet is named and skipped)")
        + "."
    )
    env_files = [f"`cp {p}.env.example {p}.env`" for _, p in served]
    if env_files:
        steps.append(
            f"{len(steps) + 1}. **Settings.** Copy the example settings and fill in what is empty: "
            + ", ".join(env_files)
            + ". `.env` is never committed."
        )
    if compose and services:
        names = ", ".join(s["name"] for s in services)
        mail = " Mailpit shows the mail the apps send at http://localhost:8025." if any(s["name"] == "mailpit" for s in services) else ""
        steps.append(f"{len(steps) + 1}. **Services.** `make services` starts {names} in Docker and waits until they are ready.{mail}")
    has = lambda t: any(p["commands"].get(t) for p, _ in served)  # noqa: E731
    if has("migrate") or (has("seed") and seeds(answers)):
        parts_ = ["`make migrate` creates the tables"] if has("migrate") else []
        if has("seed") and seeds(answers):
            parts_.append("`make seed` loads the seed data (safe to run twice)")
        steps.append(f"{len(steps) + 1}. **Database.** " + ", then ".join(parts_) + ".")
    urls = ", ".join(f"{(p.rstrip('/') or 'the app')} on http://localhost:{pk['health']['port']}{pk['health']['path']}" for pk, p in served)
    if has("dev"):
        steps.append(f"{len(steps) + 1}. **Run.** `make dev` starts {'every app' if apps else 'the app'}: {urls}.")
    checks = [f"`make {t}`" for t in ("test", "lint", "typecheck", "e2e") if has(t)]
    if checks:
        steps.append(f"{len(steps) + 1}. **Check.** " + ", ".join(checks) + " run what CI runs.")
    if apps:
        steps.append("\nEach repo-wide target also has a per-app form, such as `make backend-test`.")
    if compose and full_stack(answers):
        migrate = [
            f"`docker compose run --rm {_name(p.split('/')[1] if p else repo['kind'])} {' '.join(pk['compose']['migrate'])}`"
            for pk, p in served
            if (pk.get("compose") or {}).get("migrate")
        ]
        steps.append(
            "\nTo run everything in containers instead: `make up` builds each app's image and starts it with the services"
            + (f"; apply the migrations there with {', '.join(migrate)}" if migrate else "")
            + ". `make down` stops it all."
        )
    return "\n".join(steps)
