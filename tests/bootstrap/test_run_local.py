"""Tests for skills/bootstrap/scripts/run_local.py: the root Makefile of an apps repo, docker-compose.yml and the
README's run steps (#80, ADR 0023)."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

import yaml

for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import env_example  # noqa: E402
import run_local  # noqa: E402
import setup_files  # noqa: E402
from packs import extra_commands, load_packs, pack_problems  # noqa: E402

PACKS = load_packs(ROOT / "stack-packs")


def questions() -> list[dict]:
    """Every question of data/questionnaire.yaml, wherever it sits."""
    out, todo = [], [yaml.safe_load((ROOT / "data" / "questionnaire.yaml").read_text())]
    while todo:
        node = todo.pop()
        if isinstance(node, dict):
            out += [node] if "id" in node and "options" in node else []
            todo += list(node.values())
        elif isinstance(node, list):
            todo += node
    return out


SERVED = [(PACKS["django"], "apps/backend/"), (PACKS["react-vite"], "apps/web/")]
IMAGE = "ghcr.io/example/toolchain:1@sha256:" + "a" * 64
# A pack with a dev container, so these tests do not depend on how a shipped pack sets its own up.
DEVBOX = {
    "id": "devbox",
    "toolchain": {"name": "python-uv"},
    "commands": {"install": ["uv", "sync"], "dev": ["uv", "run", "serve"]},
    "health": {"path": "/healthz", "port": 8000},
    "compose": {
        "image": IMAGE,
        "cache": ["/app/.venv"],
        "migrate": ["uv", "run", "migrate"],
        "dev": ["uv", "run", "serve", "--host", "0.0.0.0"],
        "env": {"APP_DEBUG": "true"},
    },
}
REPO = {"name": "slotwise", "kind": "apps", "path": "slotwise"}
PARTS = [("backend", "apps/backend/"), ("web", "apps/web/"), ("mobile", "apps/mobile/")]


def answers(**over):
    base = {
        "D2": "Django",
        "C2": "React + Vite SPA",
        "E2": "React Native (Expo)",
        "D3": "PostgreSQL",
        "D5": "None",
        "D10": "None",
        "D12": "AWS SES",
        "F10": "Docker Compose",
        "F11": "Dockerfile per app + docker-compose for the full stack",
        "F12": ["Mailpit (email)"],
        "F16": "Seed command for local and staging; staging has no real personal data (anonymised copies only)",
        "C1": "Yes",
    }
    base.update(over)
    return {k: {"value": v} for k, v in base.items()}


class ServicesTest(unittest.TestCase):
    def test_every_image_is_pinned_by_digest(self):
        for s in run_local.load_services():
            self.assertRegex(s["image"], r"^[a-z0-9./-]+:[A-Za-z0-9._-]+@sha256:[0-9a-f]{64}$", s["name"])

    def test_the_database_follows_d3(self):
        for d3, image in (("PostgreSQL", "postgres:"), ("MySQL", "mysql:"), ("MongoDB", "mongo:")):
            names = {s["name"]: s["image"] for s in run_local.services_for(answers(D3=d3), run_local.load_services())}
            self.assertTrue(names["db"].startswith(image), d3)
        none = run_local.services_for(answers(D3="DynamoDB", F12=["None"]), run_local.load_services())
        self.assertEqual(none, [])

    def test_cache_and_mailpit_only_when_asked(self):
        got = lambda **a: {s["name"] for s in run_local.services_for(answers(**a), run_local.load_services())}  # noqa: E731
        self.assertEqual(got(), {"db", "mailpit"})
        self.assertEqual(got(D5="Redis / Valkey", F12=["None"]), {"db", "cache"})


class ComposeTest(unittest.TestCase):
    def compose(self, **over):
        a = answers(**over)
        text = run_local.compose_file(REPO, SERVED, a, "slotwise", run_local.services_for(a, run_local.load_services()))
        return yaml.safe_load(text)

    def test_full_stack_runs_the_apps_against_the_services(self):
        doc = self.compose()
        self.assertEqual(doc["name"], "slotwise")  # a fixed project name: stable container and volume names
        self.assertEqual(set(doc["services"]), {"db", "mailpit", "backend", "web"})
        backend = doc["services"]["backend"]
        self.assertEqual(backend["env_file"], [{"path": "apps/backend/.env", "required": False}])
        # localhost in the .env points at the service by name inside Compose
        self.assertEqual(backend["environment"]["DATABASE_URL"], "postgres://slotwise:slotwise@db:5432/slotwise")
        self.assertEqual(backend["environment"]["SMTP_HOST"], "mailpit")
        self.assertEqual(set(backend["depends_on"]), {"db", "mailpit"})
        self.assertEqual(doc["services"]["db"]["environment"]["POSTGRES_DB"], "slotwise")
        self.assertIn("db-data", doc["volumes"])
        # local passwords and debug settings: every published port is on this machine only
        for name, service in doc["services"].items():
            for port in service["ports"]:
                self.assertTrue(port.startswith("127.0.0.1:"), f"{name}: {port}")

    def test_every_app_with_a_dev_container_has_a_healthcheck(self):
        """#96: `up --wait` must wait for the app to answer, not just for its container to start."""
        doc = self.compose()
        web = doc["services"]["web"]["healthcheck"]["test"]  # react-vite: a Node image, no check of its own
        self.assertEqual(web[0], "CMD-SHELL")  # an apps repo: healthy while the app is not created yet (#122)
        self.assertIn("|| node -e ", web[1])
        self.assertIn("http://127.0.0.1:5173/healthz", web[1])
        self.assertIn("healthcheck", doc["services"]["backend"])  # django names its own
        health = {"path": "/healthz", "port": 8000}
        self.assertEqual(run_local.default_healthcheck("golang:1@sha256:x", health)[0], "curl")
        java = run_local.default_healthcheck("eclipse-temurin:25-jdk", health)  # #102: no curl or wget there
        self.assertEqual(java[:2], ["bash", "-c"])
        self.assertIn("/dev/tcp/127.0.0.1/8000", java[2])
        self.assertIn("GET /healthz HTTP/1.0\\r\\n\\r\\n", java[2])
        self.assertEqual(run_local.default_healthcheck("python:3@sha256:x", {"path": "/", "port": 1}), [])

    def test_web_app_reaches_the_api_through_its_own_origin(self):
        """#103: the web app forwards /api to the backend; Compose tells it where the backend is."""
        web = self.compose()["services"]["web"]  # monorepo: the backend is a service here
        self.assertEqual(web["environment"]["API_PROXY_TARGET"], "http://backend:8000")
        self.assertEqual(web["depends_on"]["backend"], {"condition": "service_healthy"})
        self.assertNotIn("extra_hosts", web)
        a = answers()
        services = run_local.services_for(a, run_local.load_services())
        web_repo = {"name": "w", "kind": "web"}
        alone = yaml.safe_load(run_local.compose_file(web_repo, [(PACKS["react-vite"], "")], a, "s", services))
        web = alone["services"]["web"]  # no backend repo in the project: a backend on this machine
        self.assertEqual(web["environment"]["API_PROXY_TARGET"], "http://host.docker.internal:8000")
        self.assertEqual(web["extra_hosts"], ["host.docker.internal:host-gateway"])
        self.assertNotIn("backend", web.get("depends_on", {}))
        self.assertNotIn("networks", alone)
        self.assertNotIn("API_PROXY_TARGET", self.compose()["services"]["backend"].get("environment", {}))

    def test_web_repo_reaches_the_backend_repo_over_its_network(self):
        """PR #104 review: the backend repo publishes its port on 127.0.0.1 only, which a container cannot reach on
        Linux Docker Engine, so the web repo's container joins the backend repo's Compose network instead."""
        a = answers()
        others = [{"name": "Slotwise-API", "kind": "backend"}, {"name": "slotwise-infra", "kind": "infra"}]
        text = run_local.compose_file({"name": "slotwise-web", "kind": "web"}, [(PACKS["react-vite"], "")], a, "slotwise", [], others)
        compose = yaml.safe_load(text)
        web = compose["services"]["web"]
        self.assertEqual(web["environment"]["API_PROXY_TARGET"], "http://backend:8000")
        self.assertEqual(web["networks"], ["default", run_local.BACKEND_NETWORK])
        self.assertNotIn("extra_hosts", web)
        self.assertEqual(web["ports"], ["127.0.0.1:${HOST_WEB_PORT:-5173}:5173"])  # still this machine only
        self.assertEqual(compose["networks"][run_local.BACKEND_NETWORK], {"name": "slotwise-api_default", "external": True})
        # the backend repo's own Compose: that project name, and a service called backend
        backend = yaml.safe_load(
            run_local.compose_file(others[0], [(PACKS["fastapi"], "")], a, "slotwise", run_local.services_for(a, run_local.load_services()))
        )
        self.assertEqual(f"{backend['name']}_default", "slotwise-api_default")
        self.assertIn("backend", backend["services"])
        steps = run_local.run_steps(
            {"name": "slotwise-web", "kind": "web"}, [("web", "")], [(PACKS["react-vite"], "")], a, [], True, others
        )
        self.assertIn("network ... not found", steps)

    def test_every_web_pack_sends_the_backend_its_own_host(self):
        """PR #104 review: one Host contract. The backend gets its own Host (a hosted backend routes by it), the
        browser's host and scheme in X-Forwarded-Host and -Proto. Node's fetch and h3 send the target's Host; the
        dev servers need changeOrigin, nginx $proxy_host. The Node proxies' own tests check their headers."""
        packs = ROOT / "stack-packs"
        self.assertIn("changeOrigin: true, xfwd: true", (packs / "react-vite/files/vite.config.ts.tmpl").read_text())
        angular = (packs / "angular/files/proxy.conf.mjs").read_text()
        self.assertIn("changeOrigin: true,", angular)
        self.assertIn("xfwd: true", angular)
        for pack in ("react-vite", "angular"):
            conf = (packs / pack / "files/nginx/api.conf.template").read_text()
            self.assertIn("proxy_set_header Host $proxy_host;", conf)
            self.assertIn("proxy_set_header X-Forwarded-Host $http_host;", conf)
        for test in (
            "sveltekit/files/src/lib/server/proxy.test.ts",
            "nextjs/files/tests/api-proxy.test.ts",
            "nuxt/files/test/proxy.test.ts",
        ):
            self.assertRegex((packs / test).read_text(), r"(?i)x-forwarded-host", test)
        # Rails answers only localhost in development unless told: the Compose service name a proxy sends
        self.assertIn('config.hosts << "backend"', (packs / "rails/files/config/initializers/hosts.rb").read_text())

    def test_image_proxy_checks_an_https_backends_certificate(self):
        """nginx checks neither the name nor the chain of an https upstream unless told to (#103)."""
        for pack in ("react-vite", "angular"):
            with self.subTest(pack=pack):
                conf = (ROOT / "stack-packs" / pack / "files" / "nginx" / "api.conf.template").read_text()
                for line in ("proxy_ssl_verify on;", "proxy_ssl_server_name on;", "proxy_ssl_trusted_certificate /etc/ssl/certs/"):
                    self.assertIn(line, conf)

    def test_every_backend_pack_serves_on_the_port_a_web_repo_expects(self):
        """A web repo's Compose points at BACKEND_PORT on this machine (#103). Next.js (full-stack) is its own web app."""
        options = {q["id"]: set(q["options"]) for q in questions() if q["id"] in ("C2", "D2")}
        backends = [p for p in PACKS.values() if set(p["matches"]) & options["D2"] and not set(p["matches"]) & options["C2"]]
        self.assertGreater(len(backends), 5)
        for pack in backends:
            with self.subTest(pack=pack["id"]):
                self.assertEqual(pack["health"]["port"], run_local.BACKEND_PORT)

    def test_each_repo_of_a_project_has_its_own_compose_project(self):
        """#102: two repos named their Compose project after the project, so one repo's reset deleted the other's
        database volume."""
        a = answers()
        services = run_local.services_for(a, run_local.load_services())
        names = {
            yaml.safe_load(run_local.compose_file(repo, SERVED, a, "slotwise", services))["name"]
            for repo in ({"name": "slotwise-api", "kind": "backend"}, {"name": "Slotwise-Web", "kind": "web"})
        }
        self.assertEqual(names, {"slotwise-api", "slotwise-web"})

    def test_spring_gets_its_database_user_and_password_in_compose(self):
        """#102: Compose gave Spring the database URL only; without a .env the app had no password and stopped."""
        pack = {"id": "spring-boot", "compose": {}, "health": {"path": "/healthz", "port": 8000}}
        a = answers()
        env = run_local.app_env(
            "backend",
            pack,
            a,
            {"slug": "slotwise", "db": "slotwise"},
            run_local.services_for(a, run_local.load_services()),
            env_example.load_groups(),
        )
        self.assertEqual(env["SPRING_DATASOURCE_URL"], "jdbc:postgresql://db:5432/slotwise")
        self.assertEqual(env["SPRING_DATASOURCE_USERNAME"], "slotwise")
        self.assertEqual(env["SPRING_DATASOURCE_PASSWORD"], "slotwise")

    def test_a_dev_container_installs_migrates_and_reloads(self):
        a = answers()
        text = run_local.compose_file(
            REPO, [(DEVBOX, "apps/backend/")], a, "slotwise", run_local.services_for(a, run_local.load_services())
        )
        app = yaml.safe_load(text)["services"]["backend"]
        self.assertEqual(app["image"], IMAGE)
        self.assertEqual(app["command"], ["sh", "-c", "uv sync && uv run migrate && uv run serve --host 0.0.0.0"])
        self.assertEqual(app["volumes"], ["./apps/backend:/app", "backend-cache-0:/app/.venv"])  # source live, packages apart
        self.assertEqual(app["environment"]["APP_DEBUG"], "true")
        self.assertEqual(app["depends_on"]["db"], {"condition": "service_healthy"})
        self.assertIn("backend-cache-0", yaml.safe_load(text)["volumes"])

    def test_celery_workers_run_beside_the_app_once_it_is_healthy(self):
        pack = {
            **DEVBOX,
            "compose": {
                **DEVBOX["compose"],
                "healthcheck": ["python", "-c", "check"],
                "workers": [
                    {"name": "worker", "when": "D8 = Celery + Beat", "command": ["uv", "run", "celery", "worker"]},
                    {"name": "flower", "when": "D8 = Celery + Beat", "command": ["uv", "run", "celery", "flower"], "port": 5555},
                    {"name": "jobs", "when": "D8 = River (Go)", "command": ["never"]},
                ],
            },
        }
        a = answers(D8="Celery + Beat")
        text = run_local.compose_file(REPO, [(pack, "apps/backend/")], a, "slotwise", run_local.services_for(a, run_local.load_services()))
        doc = yaml.safe_load(text)["services"]
        self.assertEqual(doc["backend"]["healthcheck"]["test"], ["CMD", "python", "-c", "check"])
        self.assertEqual(doc["backend-worker"]["command"], ["uv", "run", "celery", "worker"])
        self.assertEqual(doc["backend-worker"]["volumes"], ["./apps/backend:/app", "backend-cache-0:/app/.venv"])
        self.assertEqual(doc["backend-worker"]["depends_on"]["backend"], {"condition": "service_healthy"})
        self.assertEqual(doc["backend-flower"]["ports"], ["127.0.0.1:${HOST_BACKEND_FLOWER_PORT:-5555}:5555"])
        self.assertNotIn("backend-jobs", doc)  # its answer was not given
        self.assertNotIn("backend-worker", self.compose(D8="None")["services"])

    def test_services_only_leaves_the_apps_out(self):
        doc = self.compose(F11="docker-compose for services only (DB, cache), apps run natively")
        self.assertEqual(set(doc["services"]), {"db", "mailpit"})  # even apps whose pack has a dev container

    def test_up_starts_the_services_then_the_apps_here_for_services_only(self):
        a = answers(F11="docker-compose for services only (DB, cache), apps run natively")
        services = run_local.services_for(a, run_local.load_services())
        _, make = run_local.compose_make(a, services, SERVED, True)
        self.assertIn("up: ## Start the services in Docker, then every app on this machine", make)
        self.assertIn("\tdocker compose up -d --wait db mailpit\n\t$(MAKE) --no-print-directory dev", make)

    def test_readme_names_the_other_repos_and_which_to_start_first(self):
        """#102: neither README mentioned the other repo or how to run both together."""
        a = answers()
        others = [{"name": "todo-api", "kind": "backend"}, {"name": "todo-web", "kind": "web"}]
        web = run_local.run_steps({"name": "todo-web", "kind": "web"}, [("web", "")], [(PACKS["react-vite"], "")], a, [], True, others[:1])
        self.assertIn("`todo-api` (backend)", web)
        self.assertIn("Start the backend first", web)
        api = run_local.run_steps(
            {"name": "todo-api", "kind": "backend"}, [("backend", "")], [(PACKS["django"], "")], a, [], True, others[1:]
        )
        self.assertIn("`todo-web` (web)", api)
        self.assertIn("Start this one first", api)
        alone = run_local.run_steps({"name": "x", "kind": "backend"}, [("backend", "")], [(PACKS["django"], "")], a, [], True, [])
        self.assertNotIn("other repos", alone)

    def test_local_mail_and_files_only_when_the_app_uses_them(self):
        """#103: Mailpit and S3 started although D12 (email) and D10 (files) were None."""
        services = run_local.load_services()
        both = "Mailpit (email), SeaweedFS S3 (file storage)"
        names = {s["name"] for s in run_local.services_for(answers(F12=both, D10="S3", D12="AWS SES"), services)}
        self.assertTrue({"mailpit", "s3"} <= names)
        names = {s["name"] for s in run_local.services_for(answers(F12=both, D10="None", D12="None"), services)}
        self.assertFalse({"mailpit", "s3"} & names)

    def test_wanted_only_for_compose_answers(self):
        self.assertTrue(run_local.wants_compose(answers()))
        self.assertTrue(run_local.wants_compose(answers(F10="None")))
        self.assertFalse(run_local.wants_compose(answers(F10="None", F11="No Docker")))


class MakefileTest(unittest.TestCase):
    def test_each_app_and_every_app(self):
        phony, setup, make = run_local.apps_make(SERVED, answers())
        self.assertIn("backend-test:\n\tcd apps/backend && uv run pytest", make)
        self.assertIn("test: backend-test web-test", make)
        self.assertIn("seed: backend-seed", make)
        self.assertIn("\t$(MAKE) -j2 --no-print-directory backend-dev web-dev", make)
        self.assertIn("migrate", phony.split())
        self.assertIn("if [ -f apps/web/package.json ]", setup)
        self.assertTrue(all(line.startswith("\t") for line in setup.splitlines()))

    def test_hooks_check_each_app_on_its_own(self):
        """#96: one app's broken toolchain must not block a change to another, so hooks run per app."""
        values = run_local.apps_hooks(SERVED)
        self.assertEqual(values["pack.apps_lint_dirs"], "backend=apps/backend web=apps/web")
        self.assertEqual(values["pack.apps_format_dirs"], "backend=apps/backend web=apps/web")
        jobs = yaml.safe_load("jobs:\n" + values["pack.apps_lefthook"])["jobs"]
        self.assertIn({"name": "web-lint", "glob": "apps/web/**", "run": "make web-lint"}, jobs)
        self.assertIn({"name": "backend-format", "glob": "apps/backend/**", "run": "make backend-format", "stage_fixed": True}, jobs)
        _, _, make = run_local.apps_make(SERVED, answers())
        for job in jobs:  # every job runs a target the Makefile has
            self.assertIn(f"\n{job['run'].split()[1]}:", "\n" + make)

    def test_no_seed_without_f16(self):
        _, _, make = run_local.apps_make(SERVED, answers(F16="None"))
        self.assertNotIn("seed", make)

    def test_compose_targets(self):
        a = answers()
        phony, make = run_local.compose_make(a, run_local.services_for(a, run_local.load_services()), SERVED, True)
        self.assertEqual(phony.split(), ["up", "services", "down", "rebuild", "ps", "logs", "reset"])
        self.assertIn("docker compose up -d --wait db mailpit", make)
        self.assertIn("up: ## Start everything in Docker", make)

    def test_up_without_docker_runs_every_app_here(self):
        a = answers(F10="None", F11="No Docker")
        phony, make = run_local.compose_make(a, [], SERVED, False)
        self.assertEqual(phony, "up")
        self.assertIn("\t$(MAKE) --no-print-directory dev", make)


class UnfinishedAppTest(unittest.TestCase):
    """#122: an app whose generator could not run must not fail the other apps' commands."""

    SAYS = "apps/web is not created yet, so it is skipped. Creating it needs pnpm and Node.js"

    def test_only_a_generators_app_can_be_unfinished(self):
        for pack in PACKS.values():
            found = run_local.unfinished(pack, "apps/x/")
            self.assertEqual(bool(found), pack["create"]["kind"] == "generator", pack["id"])
            if found:
                self.assertIn(pack["toolchain"]["name"], run_local.TOOLCHAINS)
                self.assertFalse(set("'\"()$`&|<>%") & set(found[1]), found[1])  # it goes through sh, cmd, make and YAML

    def test_no_pack_ships_the_file_that_shows_its_generator_ran(self):
        for pack in PACKS.values():
            if found := run_local.unfinished(pack, "apps/x/"):
                files = pack.folder / "files"
                self.assertFalse((files / found[0]).exists() or (files / f"{found[0]}.tmpl").exists(), pack["id"])

    def test_only_the_shopify_app_is_built_by_compose_while_unfinished(self):
        """Compose cannot skip a `build:` service, so a pack without a dev container stops `make up` (generation.md)."""
        servers = {i: p for i, p in PACKS.items() if "health" in p and run_local.unfinished(p, "apps/x/")}
        self.assertEqual([i for i, p in servers.items() if not p.get("compose", {}).get("image")], ["shopify-app"])

    def test_an_unfinished_backend_does_not_stop_the_web_app_in_compose(self):
        served = [(PACKS["django"], "apps/backend/"), (PACKS["react-vite"], "apps/web/")]
        a = answers(D8="Celery (Python)")
        doc = yaml.safe_load(run_local.compose_file({**REPO}, served, a, "slotwise", []))
        backend, web = doc["services"]["backend"], doc["services"]["web"]
        self.assertEqual(web["depends_on"]["backend"]["condition"], "service_healthy")
        kind, check = backend["healthcheck"]["test"]
        self.assertEqual(kind, "CMD-SHELL")
        with tempfile.TemporaryDirectory() as t:  # no app yet: healthy, and the container says why and waits
            self.assertEqual(subprocess.run(["sh", "-c", check], cwd=t, check=False).returncode, 0)
            waits = backend["command"][2].split(" && ")[0]
            (Path(t) / "pyproject.toml").write_text("")
            self.assertEqual(subprocess.run(["sh", "-c", waits], cwd=t, check=False, timeout=20).returncode, 0)
        self.assertIn("apps/backend is not created yet", waits)
        for name, service in doc["services"].items():
            if name.startswith("backend-"):  # the workers wait as well
                self.assertIn("until test -f pyproject.toml", service["command"][2], name)
        # a repo of one app has no other app to protect: its commands stay plain
        alone = yaml.safe_load(run_local.compose_file({"name": "api", "kind": "backend"}, [(PACKS["django"], "")], a, "slotwise", []))
        self.assertNotIn("until test", str(alone))

    @unittest.skipUnless(shutil.which("make"), "make is not installed")
    def test_make_runs_the_ready_app_and_names_the_unfinished_one(self):
        served = [(PACKS["django"], "apps/backend/"), (PACKS["nextjs"], "apps/web/")]
        _, setup, targets = run_local.apps_make(served, answers())
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            for folder in ("apps/backend", "apps/web"):
                (root / folder).mkdir(parents=True)
            (root / "apps/backend/pyproject.toml").write_text("")
            (root / "Makefile").write_text(f"setup:\n{setup}\n\n{targets}\n")

            def make(*args):
                done = subprocess.run(["make", *args], cwd=root, capture_output=True, text=True, check=False)
                self.assertEqual(done.returncode, 0, done.stderr)
                return done.stdout

            for target in ("lint", "typecheck", "test"):
                out = make("-n", target)
                self.assertIn("cd apps/backend && ", out)
                self.assertNotIn("cd apps/web && ", out)
                self.assertIn(self.SAYS, out)
            self.assertIn(self.SAYS, make("web-lint"))  # really run: it says why, and does not fail
            self.assertIn("/buildstrata:bootstrap", make("web-lint"))
            (root / "apps/web/package.json").write_text("{}")  # the app is there: nothing to generate again
            out = make("-n", "lint")
            self.assertIn("cd apps/web && ", out)
            self.assertNotIn("not created yet", out)

    def test_mise_tasks_and_setup_say_the_same(self):
        served = [(PACKS["django"], "apps/backend/"), (PACKS["nextjs"], "apps/web/")]
        data = tomllib.loads(setup_files.mise_toml("shop", served, answers(), []))
        web = data["tasks"]["web:lint"]
        with tempfile.TemporaryDirectory() as t:
            done = subprocess.run(["sh", "-c", web["run"]], cwd=t, capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(self.SAYS, done.stdout)
        self.assertIn('if exist "package.json" (', web["run_windows"])
        self.assertTrue(any(self.SAYS in line for line in data["tasks"]["setup"]["run"]))
        self.assertTrue(any(self.SAYS in line for line in data["tasks"]["setup"]["run_windows"]))


class RunStepsTest(unittest.TestCase):
    def test_steps_in_order_and_mobile_named(self):
        """#99: what to install, then one action per step with its command, and the form for Windows without make."""
        a = answers()
        text = run_local.run_steps(REPO, PARTS, SERVED, a, run_local.services_for(a, run_local.load_services()), True)
        self.assertLess(text.index("You need:"), text.index("1. **Clone the repo.**"))
        self.assertIn("[Docker Desktop](", text)
        order = ["**Clone the repo.**", "**Install the tools", "**Settings.**", "**Start everything.**", "**Open it.**", "**Check.**"]
        positions = [text.index(o) for o in order]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("cp apps/backend/.env.example apps/backend/.env", text)
        self.assertIn("`copy apps\\backend\\.env.example apps\\backend\\.env`", text)
        self.assertIn("Mailpit, the mail the apps send: http://localhost:8025", text)
        self.assertIn("`make up` starts db, mailpit and every app in Docker", text)
        self.assertIn("Windows without make: `docker compose up --build`.", text)
        self.assertIn("Windows: `.\\setup.cmd`.", text)
        self.assertIn("/api/v1/docs shows its docs", text)
        self.assertNotIn("the app was not created", text)  # a teammate cloning the repo never needs it
        # without Docker: the database step, then `make up` on this machine, each with its mise form
        a = answers(F10="None", F11="No Docker")
        text = run_local.run_steps(REPO, PARTS, SERVED, a, [], False)
        self.assertIn("`make up` runs every app on this machine", text)
        self.assertLess(text.index("**Database.**"), text.index("**Start the apps.**"))
        self.assertIn("Windows without make: `bin\\mise run dev`.", text)
        self.assertNotIn("Docker Desktop", text)
        numbers = re.findall(r"(?m)^(\d+)\. ", text)
        self.assertEqual(numbers, [str(i) for i in range(1, len(numbers) + 1)])

    def test_admin_and_secret_steps_come_from_the_pack(self):
        """#99: only a pack that has an admin page or a local secret gets that step."""
        a = answers(D18="Yes")
        django, laravel = dict(PACKS["django"]), dict(PACKS["laravel"])
        repo = {"name": "shop-api", "kind": "backend"}
        text = run_local.run_steps(repo, [("backend", "")], [(django, "")], a, [], True)
        self.assertIn("**Create the first admin user.**", text)
        self.assertIn("uv run python manage.py createsuperuser", text)
        self.assertIn("The admin page: http://localhost:8000/admin/", text)
        self.assertNotIn("**Generate", text)
        text = run_local.run_steps(repo, [("backend", "")], [(laravel, "")], a, [], True)
        self.assertIn("**Generate `APP_KEY`.**", text)
        self.assertIn("php artisan key:generate", text)
        self.assertNotIn("admin user", text)

    def test_django_admin_step_only_with_d18_yes(self):
        """ADR 0036: the README's admin steps follow D18."""
        repo = {"name": "shop-api", "kind": "backend"}
        django = dict(PACKS["django"])
        off = run_local.run_steps(repo, [("backend", "")], [(django, "")], answers(D18="No"), [], True)
        self.assertNotIn("admin", off)
        on = run_local.run_steps(repo, [("backend", "")], [(django, "")], answers(D18="Yes"), [], True)
        self.assertIn("**Create the first admin user.**", on)

    def test_docker_doc_lists_each_target_and_its_command(self):
        """#99: docs/docker.md comes from the same targets as the Makefile, so the two never drift."""
        a = answers()
        services = run_local.services_for(a, run_local.load_services())
        doc = run_local.docker_doc(a, services, SERVED, True)
        _, targets = run_local.compose_make(a, services, SERVED, True)
        for name in re.findall(r"(?m)^([a-z]+): ##", targets):
            self.assertIn(f"| `make {name}` |", doc)
        self.assertIn("`docker compose down -v`", doc)
        self.assertEqual(run_local.docker_doc(a, [], SERVED, False), "")


class ExtrasTest(unittest.TestCase):
    def test_the_driver_follows_d3(self):
        django = PACKS["django"]
        flat = lambda d3: [" ".join(a) for a in extra_commands(django, answers(D3=d3))]  # noqa: E731
        self.assertEqual(flat("PostgreSQL"), ["uv add --no-sync psycopg==3.3.11 psycopg-binary==3.3.11"])
        self.assertEqual(flat("MySQL"), ["uv add --no-sync mysqlclient==2.3.2"])
        self.assertEqual(flat("MongoDB"), [])

    def test_extras_are_checked(self):
        pack = {**PACKS["django"], "create": {**PACKS["django"]["create"], "extras": [{"when": "D3 = PostgreSQL"}]}}
        problems = pack_problems(dict(pack), None)
        self.assertTrue(any("extras[0]: missing run" in p for p in problems), problems)


SERVICES_ONLY = "docker-compose for services only (DB, cache), apps run natively"
WEB_ALONE = [(PACKS["react-vite"], "")]
HOST_PORT = re.compile(r"^127\.0\.0\.1:\$\{([A-Z][A-Z0-9_]*):-(\d+)\}:(\d+)$")


def compose_files():
    """(label, docker-compose.yml text) for the repo shapes the trial (#123) generated."""
    out = []
    for f11 in ("Dockerfile per app + docker-compose for the full stack", SERVICES_ONLY):
        a = answers(F11=f11, D8="Celery + Beat", D5="Redis", D10="S3", F12="Mailpit (email), SeaweedFS S3 (file storage)")
        services = run_local.services_for(a, run_local.load_services())
        apps = [(PACKS["django"], "apps/backend/"), (PACKS["react-vite"], "apps/web/"), (PACKS["expo"], "apps/mobile/")]
        shapes = [(REPO, apps, services), ({"name": "x-api", "kind": "backend", "path": "x-api"}, [(PACKS["go"], "")], services)]
        shapes.append(({"name": "x-web", "kind": "web", "path": "x-web"}, WEB_ALONE, []))
        for repo, served, found in shapes:
            if run_local.compose_wanted(served, a, found):
                out.append((f"{repo['name']} {f11[:12]}", run_local.compose_file(repo, served, a, "x", found)))
    return out


class TrialFirstRunTest(unittest.TestCase):
    """The first-run bugs of the trial in #123."""

    def test_a_repo_with_nothing_to_run_in_docker_gets_no_compose(self):
        """#145: a web repo with services in Docker and its app on this machine got `services:` with nothing under it."""
        a = answers(F11=SERVICES_ONLY)
        self.assertFalse(run_local.compose_wanted(WEB_ALONE, a, []))
        self.assertTrue(run_local.compose_wanted(WEB_ALONE, answers(), []))  # the full stack runs the web app in Docker
        services = run_local.services_for(a, run_local.load_services())
        self.assertTrue(run_local.compose_wanted([(PACKS["django"], "")], a, services))
        phony, make = run_local.compose_make(a, [], WEB_ALONE, False)
        self.assertEqual(phony, "up")
        self.assertIn("nothing of this repo runs in Docker", make)
        self.assertEqual(run_local.docker_doc(a, [], WEB_ALONE, False), "")
        steps = run_local.run_steps({"name": "x-web", "kind": "web"}, [("web", "")], WEB_ALONE, a, [], False)
        self.assertNotIn("Docker", steps)

    def test_every_compose_file_has_services(self):
        """#145: `services must be a mapping`."""
        files = compose_files()
        self.assertGreaterEqual(len(files), 4)
        for label, text in files:
            services = yaml.safe_load(text)["services"]
            self.assertTrue(isinstance(services, dict) and services, label)

    @unittest.skipUnless(shutil.which("docker"), "docker is not installed")
    def test_docker_accepts_every_compose_file(self):
        """#145: every generated Compose file passes `docker compose config`."""
        for label, text in compose_files():
            with tempfile.TemporaryDirectory() as t:
                (Path(t) / "docker-compose.yml").write_text(text)
                done = subprocess.run(["docker", "compose", "config", "-q"], cwd=t, capture_output=True, text=True, check=False)
            self.assertEqual(done.returncode, 0, f"{label}: {done.stderr}")

    def test_the_readmes_windows_command_is_the_one_of_the_docker_page(self):
        """#146: the README said `docker compose up -d --wait db, mailpit, s3`."""
        a = answers(F11=SERVICES_ONLY, D10="S3", F12="Mailpit (email), SeaweedFS S3 (file storage)")
        services = run_local.services_for(a, run_local.load_services())
        self.assertGreaterEqual(len(services), 3)
        steps = run_local.run_steps(REPO, PARTS, SERVED, a, services, True)
        command = re.search(r"Windows without make: `(docker compose up [^`]*)`", steps).group(1)
        self.assertNotIn(",", command)
        self.assertIn(f"`{command}`", run_local.docker_doc(a, services, SERVED, True))

    def test_each_host_port_can_be_changed_without_editing_the_file(self):
        """#147: another project on this computer already used 5432."""
        seen = {}
        for label, text in compose_files():
            for name, service in yaml.safe_load(text)["services"].items():
                for port in service.get("ports", []):
                    found = HOST_PORT.match(port)
                    self.assertTrue(found, f"{label} {name}: {port}")
                    variable, default, inside = found.groups()
                    self.assertEqual(default, inside, port)  # the same port as before, unless the person sets it
                    self.assertEqual(seen.setdefault(variable, default), default, variable)  # one name, one port
        self.assertEqual(seen["HOST_DB_PORT"], "5432")
        a = answers()
        services = run_local.services_for(a, run_local.load_services())
        ports = run_local.host_ports(run_local.compose_file(REPO, SERVED, a, "x", services))
        self.assertEqual(ports[0], ("HOST_DB_PORT", "5432"))
        doc = run_local.docker_doc(a, services, SERVED, True, ports)
        self.assertIn("`HOST_DB_PORT=5433`", doc)
        self.assertIn("| `HOST_DB_PORT` | 5432 |", doc)

    @unittest.skipUnless(shutil.which("docker"), "docker is not installed")
    def test_docker_uses_the_port_a_person_sets(self):
        a = answers(F11=SERVICES_ONLY)
        services = run_local.services_for(a, run_local.load_services())
        text = run_local.compose_file(REPO, SERVED, a, "x", services)
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "docker-compose.yml").write_text(text)
            variables = dict(os.environ, HOST_DB_PORT="5433")
            done = subprocess.run(["docker", "compose", "config"], cwd=t, env=variables, capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('published: "5433"', done.stdout)
