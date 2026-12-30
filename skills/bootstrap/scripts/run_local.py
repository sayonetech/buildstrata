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
import shlex
from pathlib import Path

import env_example
import yaml
from conditions import evaluate
from packs import command

SERVICES = Path(__file__).resolve().parents[3] / "data" / "compose-services.yaml"
# what a part's dependency manifest is called, by toolchain: no manifest means the app was not created yet. Never a
# file a generator pack ships in its files/: generate.py writes that one before the generator has run.
MANIFESTS = {
    "python-uv": "pyproject.toml",
    "node-pnpm": "package.json",
    "ruby-bundler": "Gemfile",
    "java-maven": "mvnw",  # the pack writes pom.xml; the generator adds the wrapper
    "go": "go.mod",
    "rust-cargo": "Cargo.toml",
    "flutter": "pubspec.yaml",
    "php-composer": "composer.json",
    "dotnet": "src/Api/Api.csproj",  # the pack writes Api.slnx
    "native-mobile": "scripts/native.sh",  # template pack: android/ or ios/ may be deleted (E3), this one stays
}
# what a person installs to have each toolchain, in words; the pack's floor is the version of the last one named
TOOLCHAINS = {
    "python-uv": "uv and Python",
    "node-pnpm": "pnpm and Node.js",
    "ruby-bundler": "Ruby",
    "java-maven": "a JDK",
    "go": "Go",
    "rust-cargo": "Rust",
    "flutter": "Flutter",
    "php-composer": "Composer and PHP",
    "dotnet": "the .NET SDK",
}


def manifest_of(pack: dict) -> str | None:
    """The file that shows the pack's app exists; a mise pack names its own."""
    return pack["toolchain"].get("manifest") or MANIFESTS.get(pack["toolchain"]["name"])


def unfinished(pack: dict, prefix: str) -> tuple[str, str] | None:
    """(the manifest that shows the app exists, what to say while it does not) for a pack whose generator creates the
    app, so may not have run (#122); None for a pack whose starter generate.py writes. The check is made when a
    command runs, so nothing has to be generated again once the app is there. The text goes through sh, cmd, make
    and YAML: no quotes, brackets or `$` in it."""
    toolchain = pack["toolchain"]["name"]
    manifest = manifest_of(pack)
    if pack.get("create", {}).get("kind") != "generator" or not manifest:
        return None
    needs = TOOLCHAINS.get(toolchain, toolchain) + " " + " or ".join(pack["toolchain"]["floor"])
    return manifest, (
        f"{prefix.rstrip('/') or 'The app'} is not created yet, so it is skipped. Creating it needs {needs}: install what is missing,"
        " then run /buildstrata:bootstrap again in the workspace folder. README.md says more."
    )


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


def compose_wanted(served: list[tuple[dict, str]], answers: dict, services: list[dict]) -> bool:
    """Whether this repo gets docker-compose.yml (and its make targets and docs/docker.md): Docker was chosen, the repo
    holds a server (a mobile app is not one), and something of it runs in Compose: a backing service, or its apps
    with the full stack. A web repo of a multi-repo project with only the services in Docker has neither (#145)."""
    servers = any("health" in p for p, _ in served)
    return servers and wants_compose(answers) and bool(services or full_stack(answers))


def host_port(service: str, port: int | str, several: bool = False) -> str:
    """A `ports:` entry on this machine only, whose host side a person can change without editing the file (#147):
    `127.0.0.1:${HOST_DB_PORT:-5432}:5432`. `several`: the service publishes more than one port, so the name says which.
    HOST_ keeps it apart from the apps' own settings: Compose reads the repo's env file, where DB_PORT may be the app's."""
    variable = "HOST_" + re.sub(r"[^A-Z0-9]", "_", service.upper()) + "_PORT" + (f"_{port}" if several else "")
    return f"127.0.0.1:${{{variable}:-{port}}}:{port}"


# Reads back what host_port writes: change the two together, or docs/docker.md loses its port table
HOST_PORT = re.compile(r"\$\{([A-Z][A-Z0-9_]*):-(\d+)\}:\d+")


def host_ports(compose_text: str) -> list[tuple[str, str]]:
    """[(variable, default port)] of a docker-compose.yml from compose_file, in order, for docs/docker.md."""
    return list(dict.fromkeys(HOST_PORT.findall(compose_text)))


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
    setup, blocks, alone = [], [], []
    for pack, prefix in served:
        kind, folder = _name(prefix.split("/")[1]), prefix.rstrip("/")
        manifest = manifest_of(pack)
        absent = unfinished(pack, prefix)
        if pack["commands"].get("install") and manifest:
            install = _make(command(pack, "install"))
            setup.append(
                f'\t@if [ -f {folder}/{manifest} ]; then echo "{folder}: {install}"; (cd {folder} && {install}); '
                f'else echo "{absent[1] if absent else f"{folder}: no {manifest}, so nothing to install"}"; fi'
            )
        lines = []
        for target, cmd in app_commands(pack, answers).items():
            if target == "dev" and not pack.get("health"):  # a mobile app's dev server needs a device and a terminal of its own
                alone.append(f"{kind}-{target}")
            else:
                by_target.setdefault(target, []).append(f"{kind}-{target}")
            lines.append(f"{kind}-{target}:\n\tcd {folder} && {_make(cmd)}")
        targets = "\n\n".join(lines)
        if absent and lines:  # one app not created yet must not fail the others' `make test` (#122)
            names = " ".join(line.split(":", 1)[0] for line in lines)
            targets = f'ifneq ($(wildcard {folder}/{absent[0]}),)\n{targets}\nelse\n{names}:\n\t@echo "{absent[1]}"\nendif'
        blocks.append(f"# {folder} ({pack['id']})\n{targets}")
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
    phony = sorted({n for names in by_target.values() for n in names} | set(by_target) | set(alone))
    return " ".join(phony), "\n".join(setup), "\n\n".join(blocks + wide)


def apps_hooks(served: list[tuple[dict, str]]) -> dict[str, str]:
    """An apps repo's hooks check only the apps a change touches (#96): for format and lint, the apps that have the
    command as `name=folder` pairs (commands.sh), and one Lefthook job per app, run only when its files are staged."""
    out: dict[str, str] = {}
    jobs = []
    for target in ("format", "lint"):
        pairs = [(_name(prefix.split("/")[1]), prefix.rstrip("/")) for pack, prefix in served if pack["commands"].get(target)]
        out[f"pack.apps_{target}_dirs"] = " ".join(f"{name}={folder}" for name, folder in pairs)
        for name, folder in pairs:
            job = [f"    - name: {name}-{target}", f'      glob: "{folder}/**"', f"      run: make {name}-{target}"]
            if target == "format":
                job.append("      stage_fixed: true")
            jobs.append("\n".join(job))
    out["pack.apps_lefthook"] = "\n".join(jobs)
    return out


def compose_make(answers: dict, services: list[dict], served: list[tuple[dict, str]], compose: bool) -> tuple[str, str]:
    """(.PHONY names, targets) to run the whole project. With Docker (F10/F11), `make up` starts every service and
    app in Compose, each app with its dev server and live reload; without it, `make up` runs every app's dev server
    on this machine. Either way, one command."""
    out = []
    if not compose:
        if any(p["commands"].get("dev") for p, _ in served):
            # #105: a repo of only mobile apps runs on this machine whatever F11 says: an app is not a server
            if not wants_compose(answers):
                why = "no Docker was chosen"
            elif any("health" in p for p, _ in served):  # #145: no service, and the apps run here
                why = "nothing of this repo runs in Docker"
            else:
                why = "a mobile app does not run in Docker"
            out.append(f"up: ## Run every app on this machine ({why}; Ctrl-C stops them)\n\t$(MAKE) --no-print-directory dev")
        return " ".join(t.split(":", 1)[0] for t in out), "\n\n".join(out)
    names = " ".join(s["name"] for s in services)
    if full_stack(answers):
        out.append(
            "up: ## Start everything in Docker (services, then each app with live reload); Ctrl-C stops it\n\tdocker compose up --build"
        )
    elif any(p["commands"].get("dev") for p, _ in served):  # F11: services in Docker, apps on this machine
        wait = f"\tdocker compose up -d --wait {names}\n" if names else ""
        out.append(
            f"up: ## Start the services in Docker, then every app on this machine; Ctrl-C stops the apps\n"
            f"{wait}\t$(MAKE) --no-print-directory dev"
        )
    if names:
        out.append(f"services: ## Start only {names} in Docker, for apps you run with make dev\n\tdocker compose up -d --wait {names}")
    out.append("down: ## Stop the containers (their data is kept)\n\tdocker compose down")
    out.append(
        "rebuild: ## Rebuild the containers from scratch and start them in the background\n"
        "\tdocker compose down\n\tdocker compose up -d --build --wait"
    )
    out.append("ps: ## Show the containers and whether they are healthy\n\tdocker compose ps")
    out.append("logs: ## Follow the containers' logs\n\tdocker compose logs -f")
    out.append("reset: ## Stop the containers and delete their data (database, caches), then start clean\n\tdocker compose down -v")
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
        for name in s.get("env_with", []):  # #102: without these Spring had a URL and no password
            if name in values:
                env[name] = values[name]
    return env


# The port every backend pack serves on (a test keeps them so), for a web app whose backend is in another repo.
BACKEND_PORT = 8000


def compose_project(repo: dict, slug: str) -> str:
    """The Compose project name of a repo: the repo's name, not the project's, so two repos of one project never
    share volumes (#102). Its network is `<name>_default`."""
    return _name(str(repo.get("name") or slug).lower())


def api_proxy(repo: dict, served: list[tuple[dict, str]], others: list[dict] = (), slug: str = "app") -> tuple[str, str, str]:
    """(API_PROXY_TARGET for this repo's web app, the Compose service it waits for or "", the other repo's Compose
    network it joins or ""). The web app forwards /api to the backend, so the browser stays on one origin (#103):
    the `backend` service when this repo holds it; else the `backend` service of the backend repo's Compose, over
    that repo's network (its ports are published on 127.0.0.1 only, which a container cannot reach on Linux Docker
    Engine); else, with no backend repo in the project, the backend on this machine."""
    for pack, prefix in served:
        if (prefix.split("/")[1] if prefix else repo["kind"]) == "backend" and "health" in pack:
            return f"http://backend:{pack['health']['port']}", "backend", ""
    for other in others:
        if other.get("kind") in ("backend", "apps"):
            return f"http://backend:{BACKEND_PORT}", "", f"{compose_project(other, slug)}_default"
    return f"http://host.docker.internal:{BACKEND_PORT}", "", ""


# The name a web repo's Compose gives the backend repo's network.
BACKEND_NETWORK = "backend-repo"


def wait_for_app(absent: tuple[str, str]) -> str:
    """The first step of an app's container in a repo of several apps: say why it is not running and wait, so the other
    apps still start (#122). It goes on by itself once the app is created."""
    return f"{{ test -f {absent[0]} || echo '{absent[1]}'; until test -f {absent[0]}; do sleep 5; done; }}"


def _app_service(
    name: str,
    folder: str,
    pack: dict,
    answers: dict,
    env: dict,
    services: list[dict],
    volumes: list[str],
    after: str = "",
    network: str = "",
) -> list[str]:
    """One app in Compose. A pack with a dev container (`compose.image`) runs its toolchain image on the mounted
    source: install, migrate, then the dev server with live reload. Otherwise the app's Dockerfile is built (F11)."""
    spec = pack.get("compose") or {}
    port = pack["health"]["port"]
    absent = unfinished(pack, folder) if folder != "." else None
    out = [f"  {name}:"]
    if spec.get("image"):
        steps = [" ".join(argv) for argv in spec.get("prepare", [])]
        steps += [command(pack, "install")] if pack["commands"].get("install") else []
        if spec.get("migrate"):
            steps.append(" ".join(spec["migrate"]))
        steps.append(" ".join(spec["dev"]))
        if absent:
            steps.insert(0, wait_for_app(absent))
        # init: a tiny init runs as PID 1 and passes `docker compose down`'s SIGTERM on, so the app stops at once
        out += [
            f"    image: {spec['image']}",
            "    init: true",
            "    working_dir: /app",
            f"    command: [sh, -c, {_quote(' && '.join(steps))}]",
        ]
        out += ["    volumes:", f"      - ./{folder}:/app" if folder != "." else "      - .:/app"]
        for i, path in enumerate(spec.get("cache", [])):
            vol = f"{name}-cache-{i}"
            volumes.append(vol)
            out.append(f"      - {vol}:{path}")
    else:
        # Compose cannot test for a file before it builds, so an unfinished app here stops `make up` (#122). Only
        # shopify-app has no `compose.image` (UnfinishedAppTest checks that); generation.md says so.
        out.append(f"    build: {folder}")
    out += _app_env_lines(folder, env)
    if env.get("API_PROXY_TARGET", "").startswith("http://host.docker.internal:"):
        # Docker Desktop has the name; Docker Engine on Linux needs this line. The app must listen on an address the
        # containers reach there, not only 127.0.0.1.
        out += ["    extra_hosts:", f"      - {_quote('host.docker.internal:host-gateway')}"]
    if network:  # this repo's own network for its services, the backend repo's for the API
        out += ["    networks:", "      - default", f"      - {BACKEND_NETWORK}"]
    out += ["    ports:", f"      - {_quote(host_port(name, port))}"]  # this machine only
    if check := spec.get("healthcheck") or default_healthcheck(spec.get("image") or "", pack["health"]):
        test = "CMD, " + ", ".join(_quote(a) for a in check)
        if absent and spec.get("image"):  # healthy while it waits, so an app that depends on it still starts
            test = f"CMD-SHELL, {_quote(f'test ! -f {absent[0]} || {shlex.join(check)}')}"
        out += ["    healthcheck:", f"      test: [{test}]", "      interval: 5s", "      timeout: 5s", "      retries: 60"]
    out += _depends(services, after)
    return out


# Dev images that have curl (the full Debian images), for packs that name no healthcheck of their own.
CURL_IMAGES = ("golang:", "rust:", "ruby:")
BASH_IMAGES = ("eclipse-temurin:",)


def default_healthcheck(image: str, health: dict) -> list[str]:
    """A check of the app's health path from inside its dev container, so `docker compose up --wait` (`make rebuild`)
    returns only once the app answers, not when the container starts (#96). Empty when the image has no tool for it."""
    url = f"http://127.0.0.1:{health['port']}{health['path']}"
    if image.startswith("node:"):  # Node 18+ has fetch
        return ["node", "-e", f"fetch('{url}').then(r => process.exit(r.ok ? 0 : 1), () => process.exit(1))"]
    if image.startswith(CURL_IMAGES):
        return ["curl", "-fsS", "-o", "/dev/null", url]
    if image.startswith(BASH_IMAGES):  # #102: no curl or wget, but bash's /dev/tcp
        port, path = health["port"], health["path"]
        probe = f'exec 3<>/dev/tcp/127.0.0.1/{port} && printf "GET {path} HTTP/1.0\\r\\n\\r\\n" >&3 && head -n 1 <&3 | grep -q " 200 "'
        return ["bash", "-c", probe]
    return []


def _app_env_lines(folder: str, env: dict) -> list[str]:
    out = ["    env_file:", f"      - path: {folder}/.env", "        required: false"]
    if env:
        out.append("    environment:")
        out += [f"      {k}: {_quote(v)}" for k, v in sorted(env.items())]
    return out


def _depends(services: list[dict], app: str = "") -> list[str]:
    names = [s["name"] for s in services] + ([app] if app else [])
    if not names:
        return []
    out = ["    depends_on:"]
    for n in names:
        out += [f"      {n}:", "        condition: service_healthy"]
    return out


def _worker_services(name: str, folder: str, pack: dict, answers: dict, env: dict, services: list[dict]) -> list[str]:
    """The app's other processes the answers ask for (D8: a Celery worker, beat and Flower), as Compose services:
    the same dev container image, source and caches as the app, started once the app is healthy."""
    spec = pack.get("compose") or {}
    values = {**answers, "pack.id": pack["id"]}
    out = []
    for w in spec.get("workers", []):
        if not evaluate(w["when"], values):
            continue
        out += [f"  {name}-{w['name']}:", f"    image: {spec['image']}", "    init: true", "    working_dir: /app"]
        argv = w["command"]
        if folder != "." and (absent := unfinished(pack, folder)):
            argv = ["sh", "-c", f"{wait_for_app(absent)} && exec {shlex.join(argv)}"]
        out.append(f"    command: [{', '.join(_quote(a) for a in argv)}]")
        out += ["    volumes:", f"      - ./{folder}:/app" if folder != "." else "      - .:/app"]
        out += [f"      - {name}-cache-{i}:{path}" for i, path in enumerate(spec.get("cache", []))]
        out += _app_env_lines(folder, env)
        if w.get("port"):
            worker = f"{name}-{w['name']}"
            out += ["    ports:", f"      - {_quote(host_port(worker, w['port']))}"]
        out += _depends(services, name)
    return out


def compose_file(
    repo: dict,
    served: list[tuple[dict, str]],
    answers: dict,
    slug: str,
    services: list[dict],
    others: list[dict] = (),
) -> str:
    """docker-compose.yml for this repo: the backing services, then every app this repo holds. `others` are the
    project's other repos: a web app reaches a backend in one of them over that repo's Compose network."""
    db = env_example.db_name(slug)
    groups = env_example.load_groups()
    fields = {"slug": slug, "db": db}
    out = [
        f"# {slug}: everything `make up` starts (F10, F11, F12). Written by Buildstrata.",
        "# Services wait until they are healthy, then each app installs"
        + (", migrates" if any((p.get("compose") or {}).get("migrate") for p, _ in served) else "")
        + " and starts with live reload.",  # #106: only an app with migrations migrates
        "# Images are pinned by digest, like the Dockerfiles. Local use only: the passwords here are not secrets.",
        # the repo's name, not the project's: two repos of one project must never share volumes (#102)
        f"name: {compose_project(repo, slug)}",
        "services:",
    ]
    volumes, networks = [], []
    for s in services:
        out.append(f"  {s['name']}:")
        out.append(f"    image: {s['image']}")
        if s.get("command"):
            out.append(f"    command: [{', '.join(_quote(a) for a in s['command'])}]")
        if s["environment"]:
            out.append("    environment:")
            out += [f"      {k}: {_quote(_fill(v, db))}" for k, v in s["environment"].items()]
        out.append("    ports:")
        several = len(s["ports"]) > 1
        out += [f"      - {_quote(host_port(s['name'], p.rsplit(':', 1)[1], several))}" for p in s["ports"]]
        if s.get("volume"):
            volumes.append(f"{s['name']}-data")
            out.append("    volumes:")
            out.append(f"      - {s['name']}-data:{s['volume']}")
        test = ", ".join(_quote(_fill(a, db)) for a in s["healthcheck"])
        out += ["    healthcheck:", f"      test: [CMD, {test}]", "      interval: 5s", "      timeout: 5s", "      retries: 20"]
    for pack, prefix in served:
        kind = prefix.split("/")[1] if prefix else repo["kind"]
        folder = prefix.rstrip("/") or "."
        if kind == "infra":
            continue
        if "health" not in pack:  # a mobile app is not a server: it runs on a device or an emulator
            out.append(f"  # {_name(kind)}: a mobile app, run on a device or an emulator with its dev command")
            continue
        if not full_stack(answers):  # F11: services only, apps run on this machine
            out.append(f"  # {_name(kind)}: runs on this machine with `make dev` (F11)")
            continue
        env = app_env(kind, pack, answers, fields, services, groups)
        after = network = ""
        if kind == "web":
            env["API_PROXY_TARGET"], after, network = api_proxy(repo, served, others, slug)
            networks += [network] if network else []
        out += _app_service(_name(kind), folder, pack, answers, env, services, volumes, after, network)
        out += _worker_services(_name(kind), folder, pack, answers, env, services)
    if volumes:
        out.append("volumes:")
        out += [f"  {v}:" for v in volumes]
    if networks:  # made by the backend repo's `make up`: until then this one stops with "network ... not found"
        out += ["networks:", "  default: {}", f"  {BACKEND_NETWORK}:", f"    name: {networks[0]}", "    external: true"]
    return "\n".join(out) + "\n"


# ---- README -----------------------------------------------------------------------------------------------


GIT_URL = "https://git-scm.com/downloads"
DOCKER_URL = "https://docs.docker.com/get-started/get-docker/"
API_DOCS = "/api/v1/docs"  # every backend pack serves its API docs here (each pack's docs/stack-conventions.md)


def _block(*lines: str) -> str:
    """A shell block inside a numbered step (indented under it, as Markdown needs)."""
    return "\n\n   ```sh\n" + "\n".join(f"   {line}" for line in lines) + "\n   ```"


def _mise(*tasks: str) -> str:
    """The Windows form of make targets that are mise tasks too (mise.toml): `bin\\mise run <task>`."""
    return ", ".join(f"`bin\\mise run {t}`" for t in tasks)


def admin_of(pack: dict, answers: dict) -> dict | None:
    """The pack's admin page block when its `when` holds (Django: D18 = Yes, ADR 0036), else None."""
    admin = pack.get("admin")
    return admin if admin and evaluate(admin.get("when", "always"), answers) else None


def run_steps(
    repo: dict,
    parts: list[tuple[str, str]],
    served: list[tuple[dict, str]],
    answers: dict,
    services: list[dict],
    compose: bool,
    others: list[dict] | None = None,
) -> str:
    """The README's "Run it locally" (#99): what to install first, then numbered steps, one action each, with the
    command to type and, where it is a make target, the form for Windows without make. Only the steps this repo has.
    `parts` is every (kind, prefix) of the repo, `served` those with a pack, `others` the project's other repos."""
    from setup_files import windows_form  # setup_files imports this module

    value = lambda qid: (answers.get(qid) or {}).get("value")  # noqa: E731
    kinds = {prefix: kind for kind, prefix in parts}
    if repo["kind"] != "apps":
        kinds = {prefix: repo["kind"] for _, prefix in served}
    apps = repo["kind"] == "apps"
    has = lambda t: any(p["commands"].get(t) for p, _ in served)  # noqa: E731
    full = bool(compose and served and full_stack(answers))
    lefthook = str(value("I9") or "").startswith("Lefthook")
    names = ", ".join(s["name"] for s in services)
    folder_of = lambda prefix: prefix.rstrip("/")  # noqa: E731

    need = [f"- [Git]({GIT_URL})"]
    if compose:
        need.append(f"- [Docker Desktop]({DOCKER_URL}) (on Linux, Docker Engine with its Compose plugin)")
    need.append(
        "- Nothing else by hand: `./setup` (step 2) installs mise and the tools pinned in `mise.toml`, and names any"
        " program only you can install (`.buildstrata/tools.json` lists them)."
    )
    out = ["You need:", "", *need, ""]

    steps: list[str] = []

    def step(title: str, text: str = "", block: tuple[str, ...] = (), windows: str = "", label: str = "Windows without make") -> None:
        s = f"{len(steps) + 1}. **{title}**" + (f" {text}" if text and not text.startswith("\n") else text)
        if block:
            s += _block(*block)
        if windows:
            s += f"\n\n   {label}: {windows}."
        steps.append(s)

    name = repo.get("name") or "this-repo"
    step("Clone the repo.", block=(f"git clone <this repo's URL> {name}", f"cd {name}"))
    step(
        "Install the tools and dependencies.",
        "`./setup` installs the pinned tools and each app's dependencies, creates each `.env` (next step)"
        + (" and installs the git hooks" if lefthook else "")
        + ", then checks for the programs only you can install. Run it again at any time: it changes nothing that is"
        " already set up.",
        block=("./setup",),
        windows="`.\\setup.cmd`",
        label="Windows",
    )
    envs = [folder_of(p) + "/.env" if folder_of(p) else ".env" for _, p in served]
    if envs:
        step(
            "Settings.",
            "`./setup` already copied each `.env.example` to `.env` where there was none (it never overwrites one)."
            " To start again from the example:",
            block=tuple(f"cp {e}.example {e}" for e in envs),
            windows=", ".join(f"`copy {e.replace('/', chr(92))}.example {e.replace('/', chr(92))}`" for e in envs),
            label="Windows",
        )
        steps[-1] += (
            "\n\n   Then fill in the empty values for the services you use: the comment above each says what it is."
            " `.env` is never committed."
        )
    for pack, prefix in served:
        for secret in pack.get("secrets") or []:
            folder = folder_of(prefix)
            cmd = shlex.join(secret["command"])
            step(
                f"Generate `{secret['name']}`.",
                f"It goes in `{folder + '/' if folder else ''}.env`; this command writes it there.",
                block=((f"cd {folder} && " if folder else "") + cmd,),
                windows=(
                    f"`cd {folder.replace('/', chr(92))} && {windows_form(secret['command'])}`"
                    if windows_form(secret["command"]) != cmd
                    else ""
                ),
                label="Windows",
            )
    migrates = any((p.get("compose") or {}).get("migrate") for p, _ in served)

    def database() -> None:
        seed = has("seed") and seeds(answers)
        if has("migrate") or seed:
            cmds = (("make migrate",) if has("migrate") else ()) + (("make seed",) if seed else ())
            what = []
            if has("migrate"):
                what.append(
                    "`make migrate` applies the migrations"
                    + (" (`make up` already did, at start: run it again after pulling new ones)" if full and migrates else "")
                )
            if seed:
                what.append("`make seed` loads the seed data (safe to run twice)")
            step(
                "Database.",
                "; ".join(what) + ". They run on this machine, against the database in `.env`.",
                block=cmds,
                windows=_mise(*(c.split()[1] for c in cmds)),
            )

    if not compose:  # the database is not in Docker: the tables first, then the apps
        database()
    if full:
        step(
            "Start everything.",
            "`make up` starts "
            + (f"{names} and " if names else "")
            + f"{'every app' if apps else 'the app'} in Docker: {'each app' if apps else 'the app'} "
            + ("waits for the services, " if names else "")
            + "installs"
            + (", applies its migrations" if migrates else "")
            + f" and starts with live reload. Ctrl-C stops {'them' if apps or names else 'it'}.",
            block=("make up",),
            windows="`docker compose up --build`",
        )
    elif compose and names and has("dev"):
        step(
            "Start everything.",
            f"`make up` starts {names} in Docker, then {'every app' if apps else 'the app'} on this machine. Ctrl-C stops the apps.",
            block=("make up",),
            windows=f"`docker compose up -d --wait {' '.join(s['name'] for s in services)}`, then {_mise('dev')}",
        )
    elif has("dev"):
        step(
            "Start the app." if not apps else "Start the apps.",
            f"`make up` runs {'every app' if apps else 'the app'} on this machine. Ctrl-C stops {'them' if apps else 'it'}.",
            block=("make up",),
            windows=_mise("dev"),
        )
    if compose:  # the database starts with `make up`
        database()
    if lefthook:
        step(
            "Git hooks.",
            "`./setup` installed them; this installs them again. Before each commit they format, lint and scan for"
            " secrets"
            + (", and they check the commit message" if str(value("I2") or "").startswith("Conventional Commits") else "")
            + ": [docs/git-hooks.md](docs/git-hooks.md).",
            block=("lefthook install",),
        )
    for pack, prefix in served:
        admin = admin_of(pack, answers)
        if not admin or not pack.get("health"):
            continue
        folder = folder_of(prefix)
        cmd = shlex.join(admin["create"])
        step(
            "Create the first admin user.",
            f"It can sign in to the admin page at http://localhost:{pack['health']['port']}{admin['path']} (with the app running).",
            block=((f"cd {folder} && " if folder else "") + cmd,),
            windows=(
                f"`{'cd ' + folder.replace('/', chr(92)) + ' && ' if folder else ''}{windows_form(admin['create'])}`"
                if windows_form(admin["create"]) != cmd
                else ""
            ),
            label="Windows",
        )
    links = []
    for pack, prefix in served:
        folder = folder_of(prefix) or "the app"
        kind = kinds.get(prefix, repo["kind"])
        health = pack.get("health")
        if kind == "infra":
            links.append(f"   - `{folder}`: infrastructure code, nothing to open (its `docs/stack-conventions.md`).")
            continue
        if not health:
            links.append(f"   - `{folder}`: runs on a device or simulator, not in a browser (its `docs/stack-conventions.md`).")
            continue
        base = f"http://localhost:{health['port']}"
        if kind == "backend":
            where = f" (`{folder}`)" if apps else ""
            links.append(f"   - The API{where}: {base}{API_DOCS} shows its docs; {base}{health['path']} answers when it runs.")
        else:
            links.append(f"   - The web app{f' (`{folder}`)' if apps else ''}: {base}")
        if admin := admin_of(pack, answers):
            links.append(f"   - The admin page: {base}{admin['path']}")
    if any(s["name"] == "mailpit" for s in services):
        links.append("   - Mailpit, the mail the apps send: http://localhost:8025")
    if links:
        step("Open it.", "\n" + "\n".join(links))
    checks = [t for t in ("test", "lint", "typecheck", "e2e") if has(t)]
    if checks:
        step(
            "Check.",
            "These run what CI runs.",
            block=tuple(f"make {t}" for t in checks),
            windows=_mise(*checks),
        )
    out.append("\n\n".join(steps))
    notes = []
    if apps:
        notes.append("Each repo-wide target also has a per-app form, such as `make backend-test`.")
    if compose:
        notes.append("Logs, stopping, a clean restart and running the apps outside Docker: [docs/docker.md](docs/docker.md).")
    for pack, prefix in served:
        if getattr(pack, "project", False):
            notes.append(
                f"{f'`{folder_of(prefix)}`' if prefix else 'This app'} ({pack['matches'][0]}) was made by Claude for this project."
                " It is not one of Buildstrata's tested starters: review it as you would any new code."
            )
    if others:  # #102: neither README said there was another repo, or which to start first
        others_ = ", ".join(f"`{o['name']}` ({o['kind']})" for o in others)
        line = f"This project has other repos too: {others_}, beside this one in the workspace folder."
        if repo["kind"] == "web" and compose and full_stack(answers) and any(o["kind"] in ("backend", "apps") for o in others):
            line += (
                " Start the backend first (`make up` in its repo): this app's container calls it over that repo's"
                ' Docker network, and `make up` here stops with "network ... not found" until it exists.'
            )
        elif repo["kind"] in ("web", "mobile") and any(o["kind"] in ("backend", "apps") for o in others):
            line += f" Start the backend first (`make up` in its repo): this app calls its API on port {BACKEND_PORT}."
        elif repo["kind"] == "backend" and any(o["kind"] in ("web", "mobile") for o in others):
            line += f" Start this one first: the web and mobile apps call its API on port {BACKEND_PORT}."
        notes.append(line)
    for note in notes:
        out += ["", note]
    return "\n".join(out)


def docker_doc(
    answers: dict,
    services: list[dict],
    served: list[tuple[dict, str]],
    compose: bool,
    ports: tuple[tuple[str, str], ...] | list[tuple[str, str]] = (),
) -> str:
    """docs/docker.md (#99): each Compose make target, what it does and the command it runs, from the same targets
    the Makefile gets, so the two never drift. Empty without Compose."""
    if not compose:
        return ""
    _, targets = compose_make(answers, services, served, compose)
    rows = []
    for block in targets.split("\n\n"):
        head, *body = block.split("\n")
        target, _, about = head.partition(": ## ")
        cmds = [line.strip().replace("$(MAKE) --no-print-directory dev", "bin\\mise run dev") for line in body if line.strip()]
        rows.append(f"| `make {target}` | {about} | " + "<br>".join(f"`{c}`" for c in cmds) + " |")
    full = full_stack(answers)
    lines = [
        "# Docker",
        "",
        "`docker-compose.yml` runs "
        + (", ".join(s["name"] for s in services) + (" and " if full else "") if services else "")
        + (("every app, each" if len(served) > 1 else "the app") + " with live reload" if full else "")
        + ", for local development."
        + (" Its passwords are not secrets: it is for this machine only." if services else ""),
        "",
        "| Command | What it does | Without make (Windows) |",
        "|---|---|---|",
        *rows,
        "",
    ]
    if full and services:
        lines += [
            "To run the apps on this machine instead, start only the services, then the apps:",
            "",
            "```sh",
            "make services",
            "make dev",
            "```",
            "",
        ]
    lines += [
        "Each app's own settings come from its `.env`; in Docker, `docker-compose.yml` sets the addresses of the"
        " services (the database is `db`, not `localhost`).",
    ]
    if ports:  # #147
        first, default = ports[0]
        lines += [
            "",
            "## A port that is already in use",
            "",
            "Each port on this machine has a setting. Set it in your shell or in a `.env` file beside"
            f" `docker-compose.yml`, for example `{first}={int(default) + 1}`, then start again. An app that runs on this"
            " machine and reaches that service at `localhost` needs the new port in its own `.env` too, and an address"
            " this page or the README gives changes with it.",
            "",
            "| Setting | Port |",
            "|---|---|",
            *(f"| `{name}` | {port} |" for name, port in ports),
        ]
    return "\n".join(lines)  # the template adds the file's one final newline
