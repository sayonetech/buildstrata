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
    "java-maven": "mvnw",  # the pack writes pom.xml; the generator adds the wrapper
    "go": "go.mod",
    "rust-cargo": "Cargo.toml",
    "flutter": "pubspec.yaml",
    "php-composer": "composer.json",
    "dotnet": "Api.slnx",
    "native-mobile": "scripts/native.sh",  # template pack: android/ or ios/ may be deleted (E3), this one stays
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
    setup, blocks, alone = [], [], []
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
            if target == "dev" and not pack.get("health"):  # a mobile app's dev server needs a device and a terminal of its own
                alone.append(f"{kind}-{target}")
            else:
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
            why = "no Docker was chosen" if not wants_compose(answers) else "a mobile app does not run in Docker"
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


def api_proxy(repo: dict, served: list[tuple[dict, str]]) -> tuple[str, str]:
    """(API_PROXY_TARGET for this repo's web app, the Compose service it waits for or ""). The web app forwards /api
    to the backend, so the browser stays on one origin (#103): the `backend` service when this repo holds it, else
    the backend another repo's Compose publishes on this machine."""
    for pack, prefix in served:
        if (prefix.split("/")[1] if prefix else repo["kind"]) == "backend" and "health" in pack:
            return f"http://backend:{pack['health']['port']}", "backend"
    return f"http://host.docker.internal:{BACKEND_PORT}", ""


def _app_service(
    name: str,
    folder: str,
    pack: dict,
    answers: dict,
    env: dict,
    services: list[dict],
    volumes: list[str],
    after: str = "",
) -> list[str]:
    """One app in Compose. A pack with a dev container (`compose.image`) runs its toolchain image on the mounted
    source: install, migrate, then the dev server with live reload. Otherwise the app's Dockerfile is built (F11)."""
    spec = pack.get("compose") or {}
    port = pack["health"]["port"]
    out = [f"  {name}:"]
    if spec.get("image"):
        steps = [" ".join(argv) for argv in spec.get("prepare", [])]
        steps += [command(pack, "install")] if pack["commands"].get("install") else []
        if spec.get("migrate"):
            steps.append(" ".join(spec["migrate"]))
        steps.append(" ".join(spec["dev"]))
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
        out.append(f"    build: {folder}")
    out += _app_env_lines(folder, env)
    if env.get("API_PROXY_TARGET", "").startswith("http://host.docker.internal:"):
        # Docker Desktop has the name; Docker Engine on Linux needs this line. There the backend's port must also be
        # published on an address the containers reach, not only 127.0.0.1.
        out += ["    extra_hosts:", f"      - {_quote('host.docker.internal:host-gateway')}"]
    out += ["    ports:", f"      - {_quote(f'127.0.0.1:{port}:{port}')}"]  # this machine only
    if check := spec.get("healthcheck") or default_healthcheck(spec.get("image") or "", pack["health"]):
        test = ", ".join(_quote(a) for a in check)
        out += ["    healthcheck:", f"      test: [CMD, {test}]", "      interval: 5s", "      timeout: 5s", "      retries: 60"]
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
        out.append(f"    command: [{', '.join(_quote(a) for a in w['command'])}]")
        out += ["    volumes:", f"      - ./{folder}:/app" if folder != "." else "      - .:/app"]
        out += [f"      - {name}-cache-{i}:{path}" for i, path in enumerate(spec.get("cache", []))]
        out += _app_env_lines(folder, env)
        if w.get("port"):
            wport = w["port"]
            out += ["    ports:", f"      - {_quote(f'127.0.0.1:{wport}:{wport}')}"]
        out += _depends(services, name)
    return out


def compose_file(repo: dict, served: list[tuple[dict, str]], answers: dict, slug: str, services: list[dict]) -> str:
    """docker-compose.yml for this repo: the backing services, then every app this repo holds."""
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
        f"name: {_name(str(repo.get('name') or slug).lower())}",
        "services:",
    ]
    volumes = []
    for s in services:
        out.append(f"  {s['name']}:")
        out.append(f"    image: {s['image']}")
        if s.get("command"):
            out.append(f"    command: [{', '.join(_quote(a) for a in s['command'])}]")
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
    for pack, prefix in served:
        kind = prefix.split("/")[1] if prefix else repo["kind"]
        folder = prefix.rstrip("/") or "."
        if "health" not in pack:  # a mobile app is not a server: it runs on a device or an emulator
            out.append(f"  # {_name(kind)}: a mobile app, run on a device or an emulator with its dev command")
            continue
        if not full_stack(answers):  # F11: services only, apps run on this machine
            out.append(f"  # {_name(kind)}: runs on this machine with `make dev` (F11)")
            continue
        env = app_env(kind, pack, answers, fields, services, groups)
        after = ""
        if kind == "web":
            env["API_PROXY_TARGET"], after = api_proxy(repo, served)
        out += _app_service(_name(kind), folder, pack, answers, env, services, volumes, after)
        out += _worker_services(_name(kind), folder, pack, answers, env, services)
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
    others: list[dict] | None = None,
) -> str:
    """The README's "Run it locally" steps. `parts` is every (kind, prefix) of the repo, `served` those with a pack,
    `others` the project's other repos."""
    value = lambda qid: (answers.get(qid) or {}).get("value")  # noqa: E731
    stack_q = {"backend": "D2", "web": "C2", "mobile": "E2"}
    packs = {prefix: pack for pack, prefix in served}
    apps = repo["kind"] == "apps"
    steps = [
        "1. **Programs.** `./setup` (Windows: `.\\setup.cmd`; or `make setup`) installs the tools pinned in `mise.toml`,"
        " then checks for the programs below (`.buildstrata/tools.json` lists them) and names what only you can install."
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
        f"{len(steps) + 1}. **Dependencies.** `./setup` installs each app's dependencies"
        + ("" if not apps else " (an app not created yet is named and skipped)")
        + "."
    )
    env_files = [f"`{p}.env`" for _, p in served]
    if env_files:
        steps.append(
            f"{len(steps) + 1}. **Settings.** `./setup` creates "
            + ", ".join(env_files)
            + " from the `.env.example` beside it when there is none (it never overwrites one): fill in what is empty."
            " `.env` is never committed."
        )
    has = lambda t: any(p["commands"].get(t) for p, _ in served)  # noqa: E731
    urls = ", ".join(
        f"{(p.rstrip('/') or 'the app')} on http://localhost:{pk['health']['port']}{pk['health']['path']}"
        for pk, p in served
        if pk.get("health")
    )
    mail = " Mailpit shows the mail the apps send at http://localhost:8025." if any(s["name"] == "mailpit" for s in services) else ""
    if compose and served and full_stack(answers):
        names = ", ".join(s["name"] for s in services)
        steps.append(
            f"{len(steps) + 1}. **Run.** `make up` starts "
            + (f"{names} and " if names else "")
            + f"{'every app' if apps else 'the app'} in Docker. Each app {'waits for the services, ' if names else ''}installs"
            + (", applies its migrations" if any((p.get("compose") or {}).get("migrate") for p, _ in served) else "")  # #106
            + f" and starts with live reload: {urls}.{mail} `make logs` follows them, `make down` stops them,"
            " `make reset` also deletes their data."
        )
        if has("seed") and seeds(answers):
            steps.append(f"{len(steps) + 1}. **Seed data.** `make seed` loads it (safe to run twice).")
    else:
        if compose and services:
            names = ", ".join(s["name"] for s in services)
            steps.append(f"{len(steps) + 1}. **Services.** `make services` starts {names} in Docker and waits until they are ready.{mail}")
        if has("migrate") or (has("seed") and seeds(answers)):
            parts_ = ["`make migrate` creates the tables"] if has("migrate") else []
            if has("seed") and seeds(answers):
                parts_.append("`make seed` loads the seed data (safe to run twice)")
            steps.append(f"{len(steps) + 1}. **Database.** " + ", then ".join(parts_) + ".")
        if has("dev"):
            steps.append(
                f"{len(steps) + 1}. **Run.** `make up` starts {'every app' if apps else 'the app'} on this machine"
                + (f": {urls}." if urls else ".")
            )  # a mobile app has no URL (#105)
    checks = [f"`make {t}`" for t in ("test", "lint", "typecheck", "e2e") if has(t)]
    if checks:
        steps.append(f"{len(steps) + 1}. **Check.** " + ", ".join(checks) + " run what CI runs.")
    if apps:
        steps.append("\nEach repo-wide target also has a per-app form, such as `make backend-test`.")
    if compose and served and full_stack(answers):
        steps.append(
            "\nTo run the apps on this machine instead: `make services` starts only the services, then `make dev`."
            if services
            else f"\nTo run {'the apps' if apps else 'the app'} on this machine instead: `make dev`."  # no services (#102)
        )
    if others:  # #102: neither README said there was another repo, or which to start first
        names = ", ".join(f"`{o['name']}` ({o['kind']})" for o in others)
        line = f"\nThis project has other repos too: {names}, beside this one in the workspace folder."
        if repo["kind"] in ("web", "mobile") and any(o["kind"] in ("backend", "apps") for o in others):
            line += f" Start the backend first (`make up` in its repo): this app calls its API on port {BACKEND_PORT}."
        elif repo["kind"] == "backend" and any(o["kind"] in ("web", "mobile") for o in others):
            line += f" Start this one first: the web and mobile apps call its API on port {BACKEND_PORT}."
        steps.append(line)
    return "\n".join(steps)
