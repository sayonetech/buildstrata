"""Tests for skills/bootstrap/scripts/run_local.py: the root Makefile of an apps repo, docker-compose.yml and the
README's run steps (#80, ADR 0023)."""

import os
import re
import sys
import unittest
from pathlib import Path

import yaml

for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import run_local  # noqa: E402
from packs import extra_commands, load_packs, pack_problems  # noqa: E402

PACKS = load_packs(ROOT / "stack-packs")
SERVED = [(PACKS["django"], "apps/backend/"), (PACKS["react-vite"], "apps/web/")]
REPO = {"name": "slotwise", "kind": "apps", "path": "slotwise"}
PARTS = [("backend", "apps/backend/"), ("web", "apps/web/"), ("mobile", "apps/mobile/")]


def answers(**over):
    base = {
        "D2": "Django",
        "C2": "React + Vite SPA",
        "E2": "React Native (Expo)",
        "D3": "PostgreSQL",
        "D5": "None",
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
        self.assertEqual(set(doc["services"]), {"db", "mailpit", "backend", "web"})
        backend = doc["services"]["backend"]
        self.assertEqual(backend["build"], "apps/backend")
        self.assertEqual(backend["env_file"], [{"path": "apps/backend/.env", "required": False}])
        # localhost in the .env points at the service by name inside Compose
        self.assertEqual(backend["environment"]["DATABASE_URL"], "postgres://slotwise:slotwise@db:5432/slotwise")
        self.assertEqual(backend["environment"]["SMTP_HOST"], "mailpit")
        self.assertEqual(backend["environment"]["DJANGO_DEBUG"], "true")
        self.assertEqual(set(backend["depends_on"]), {"db", "mailpit"})
        self.assertEqual(doc["services"]["db"]["environment"]["POSTGRES_DB"], "slotwise")
        self.assertEqual(set(doc["volumes"]), {"db-data"})
        # local passwords and debug settings: every published port is on this machine only
        for name, service in doc["services"].items():
            for port in service["ports"]:
                self.assertTrue(port.startswith("127.0.0.1:"), f"{name}: {port}")

    def test_services_only_leaves_the_apps_out(self):
        doc = self.compose(F11="docker-compose for services only (DB, cache), apps run natively")
        self.assertEqual(set(doc["services"]), {"db", "mailpit"})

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

    def test_no_seed_without_f16(self):
        _, _, make = run_local.apps_make(SERVED, answers(F16="None"))
        self.assertNotIn("seed", make)

    def test_compose_targets(self):
        a = answers()
        phony, make = run_local.compose_make(a, run_local.services_for(a, run_local.load_services()))
        self.assertEqual(phony.split(), ["services", "up", "down", "ps", "logs", "reset"])
        self.assertIn("docker compose up -d --wait db mailpit", make)


class RunStepsTest(unittest.TestCase):
    def test_steps_in_order_and_mobile_named(self):
        a = answers()
        text = run_local.run_steps(REPO, PARTS, SERVED, a, run_local.services_for(a, run_local.load_services()), True)
        order = [
            "**Programs.**",
            "**Create the apps",
            "**Dependencies.**",
            "**Settings.**",
            "**Services.**",
            "**Database.**",
            "**Run.**",
            "**Check.**",
        ]
        positions = [text.index(o) for o in order]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("`apps/mobile` (React Native (Expo)): Buildstrata does not generate this stack yet", text)
        self.assertIn("`cp apps/backend/.env.example apps/backend/.env`", text)
        self.assertIn("http://localhost:8025", text)
        numbers = re.findall(r"(?m)^(\d+)\. ", text)
        self.assertEqual(numbers, [str(i) for i in range(1, len(numbers) + 1)])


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
