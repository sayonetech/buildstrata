"""Parts whose stack has no tested starter (#119, ADR 0047): named with the typed text, served by a project-only pack."""

import contextlib
import io
import json
import shutil
import socket
import sys
import tempfile
import tomllib
import unittest
import unittest.mock
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import generate  # noqa: E402
import packs  # noqa: E402
import preview  # noqa: E402
import render  # noqa: E402
import run_local  # noqa: E402
import setup_files  # noqa: E402
import stackpack  # noqa: E402

PACK = """\
id: {id}
matches: ["{match}"]
toolchain: {{name: node-pnpm, floor: ["22.22.3"], pnpm: "10.0.0", check: [node, --version]}}
create: {{kind: none}}
commands: {{test: [pnpm, test]}}
health: {{path: /healthz, port: 8000}}
"""


def answer(value, other=None):
    entry = {"value": value, "source": "user"}
    return entry | ({"other": other} if other else {})


def profile(layout="apps", web=None):
    answers = {"D2": answer("Other", "Hono on Bun"), "C1": answer("Yes" if web else "No"), "E1": answer("No")}
    if web:
        answers["C2"] = web
    repo = {"name": "demo", "path": "demo", "kind": layout, "stack": "Other"}
    return {"answers": answers, "repos": [repo]}


class ProjectPacks(unittest.TestCase):
    def setUp(self):
        self.ws = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.ws, ignore_errors=True)

    def add(self, pid, match):
        folder = self.ws / "stack-packs" / pid
        folder.mkdir(parents=True)
        (folder / "pack.yaml").write_text(PACK.format(id=pid, match=match))

    def test_typed_text_stands_for_other_in_both_layouts(self):
        for layout in ("apps", "backend"):
            p = profile(layout)
            self.assertEqual(generate.part_stack(p["repos"][0], p, "backend"), "Hono on Bun", layout)

    def test_a_workspace_without_packs_changes_nothing(self):
        self.assertEqual(list(generate.load_stack_packs(ROOT, self.ws)), list(generate.load_stack_packs(ROOT)))

    def test_a_project_pack_serves_the_typed_stack(self):
        self.add("hono", "Hono on Bun")
        loaded = generate.load_stack_packs(ROOT, self.ws)
        self.assertTrue(loaded["hono"].project)
        self.assertFalse(loaded["fastapi"].project)
        for layout, prefix in (("apps", "apps/backend/"), ("backend", "")):
            p = profile(layout)
            self.assertEqual([(k["id"], at) for k, at in generate.packs_of(p["repos"][0], p, loaded)], [("hono", prefix)])

    def test_a_project_pack_cannot_replace_a_tested_starter(self):
        self.add("fastapi", "Hono on Bun")
        with self.assertRaisesRegex(generate.GenerateError, "fastapi"):
            generate.load_stack_packs(ROOT, self.ws)

    def test_a_project_pack_cannot_take_an_option_a_starter_serves(self):
        served = generate.load_stack_packs(ROOT)["fastapi"]["matches"][0]
        self.add("mine", served)
        with self.assertRaisesRegex(generate.GenerateError, "already served by fastapi"):
            generate.load_stack_packs(ROOT, self.ws)

    def test_the_plan_and_the_preview_name_the_missing_part(self):
        p = profile(web=answer("Other", "Astro"))
        entries = stackpack.plan(p, generate.load_stack_packs(ROOT), self.ws)
        self.assertEqual(
            [(e["status"], e["kind"], e["stack"]) for e in entries], [("no-pack", "backend", "Hono on Bun"), ("no-pack", "web", "Astro")]
        )
        text = "\n".join(preview.missing_text({"missing": entries}))
        self.assertIn("demo/apps/web: Astro. No tested starter", text)
        self.assertNotIn("Other", text)

    def test_the_preview_collects_the_missing_parts(self):
        p = profile(web=answer("Other", "Astro"))
        with unittest.mock.patch.object(preview, "load_packs_for_plan", return_value=(p, generate.load_stack_packs(ROOT))):
            part = preview.commands_part(self.ws / "project-profile.yaml", ROOT, self.ws)
        self.assertEqual([e["stack"] for e in part["missing"]], ["Hono on Bun", "Astro"])
        self.assertEqual((part["offered"], part["not_offered"]), ([], []))


MISE_PACK = {
    "id": "phoenix",
    "matches": ["Phoenix"],
    "toolchain": {
        "name": "mise",
        "floor": ["2026.12"],
        "check": ["mise", "--version"],
        "tools": {"erlang": "28.1", "elixir": "1.19.0-otp-28"},
        "manifest": "mix.exs",
    },
    "create": {"kind": "none"},
    "commands": {"install": ["mix", "deps.get"], "test": ["mix", "test"]},
    "health": {"path": "/healthz", "port": 8000},
}


class MiseToolchain(unittest.TestCase):
    def problems(self, **toolchain):
        return packs.pack_problems(MISE_PACK | {"toolchain": MISE_PACK["toolchain"] | toolchain}, None)

    def test_a_valid_pack_has_no_problems(self):
        self.assertEqual(self.problems(), [])

    def test_tools_are_exact_versions_of_registry_names(self):
        for tools in ({}, {"elixir": "latest"}, {"npm:evil": "1.0"}, {"--yes": "1.0"}, {"elixir": 1.19}, {"elixir": "1.0; rm"}, None):
            self.assertTrue(any("tools" in p for p in self.problems(tools=tools)), tools)

    def test_the_manifest_stays_inside_the_app(self):
        for manifest in ("/etc/passwd", "../mix.exs", "", None):
            self.assertTrue(any("manifest" in p for p in self.problems(manifest=manifest)), manifest)

    def test_only_a_project_pack_may_use_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "phoenix").mkdir()
            (Path(tmp) / "phoenix" / "pack.yaml").write_text(yaml.safe_dump(MISE_PACK))
            self.assertTrue(packs.load_packs(Path(tmp), project=True)["phoenix"].project)
            with self.assertRaisesRegex(packs.PackError, "only for a pack made for one project"):
                packs.load_packs(Path(tmp))

    def test_mise_toml_pins_the_tools_and_setup_waits_for_the_manifest(self):
        text = setup_files.mise_toml("demo", [(MISE_PACK, "apps/backend/")], {}, [])
        tools = tomllib.loads(text)["tools"]
        self.assertEqual((tools["erlang"], tools["elixir"]), ("28.1", "1.19.0-otp-28"))
        self.assertIn("if [ -f apps/backend/mix.exs ]", text)

    def test_an_app_already_there_is_seen_by_its_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(generate.app_file(Path(tmp), pack=MISE_PACK))
            (Path(tmp) / "mix.exs").touch()
            self.assertEqual(generate.app_file(Path(tmp), pack=MISE_PACK), "mix.exs")

    def test_every_ci_job_that_installs_sets_mise_up_first(self):
        values = packs.pack_values(MISE_PACK) | {"pack.dir": "apps/backend"}
        for name, jobs in (("common/.github/workflows/ci.yml.tmpl", 4), ("partials/ci-app-setup.yml.tmpl", 1)):
            text = (ROOT / "templates" / name).read_text()
            self.assertEqual(text.count("jdx/mise-action@"), jobs, name)
        shown = render.render(text, {"answers": {}}, name="ci-app-setup", pack_values=values)
        self.assertLess(shown.index("jdx/mise-action@"), shown.index("mix deps.get"))
        self.assertIn(f'version: "{setup_files.MISE_VERSION}"', shown)


SERVER = """import http.server, sys
if "--die" in sys.argv:
    sys.exit("no database at " + __file__)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/healthz" else 404)
        self.end_headers()
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""


class Check(unittest.TestCase):
    """`stackpack.py check` on a part made for this project, with real commands."""

    def setUp(self):
        self.out = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.out, ignore_errors=True)
        self.repo = self.out / "demo"
        (self.repo / ".buildstrata").mkdir(parents=True)
        (self.repo / "README.md").write_text("# demo\n\nText.\n\n## Getting started\n")
        digest = generate.digest((self.repo / "README.md").read_text())
        (self.repo / generate.MANIFEST).write_text(json.dumps({"files": {"README.md": digest}}))
        (self.repo / "serve.py").write_text(SERVER)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]

    def check(self, test="pass", dev=()):
        commands = {"test": [sys.executable, "-c", test], "dev": [sys.executable, "serve.py", str(self.port), *dev]}
        pack = packs.Pack(MISE_PACK | {"toolchain": {"name": "go", "floor": ["1"]}, "commands": commands}, self.out)
        pack["health"] = {"path": "/healthz", "port": self.port}
        pack.project = True
        p = profile("backend")
        p["answers"]["D2"]["other"] = "Phoenix"
        with contextlib.redirect_stdout(io.StringIO()) as shown, contextlib.redirect_stderr(io.StringIO()):
            code = stackpack.check_repo(p, {"phoenix": pack}, self.out, "demo")
        return code, json.loads(shown.getvalue())["parts"][0], (self.repo / "README.md").read_text()

    def port_is_free(self):
        with socket.socket() as s:
            return s.connect_ex(("127.0.0.1", self.port)) != 0

    def test_a_working_app_passes_and_is_stopped(self):
        code, part, readme = self.check()
        self.assertEqual((code, part["passed"], part["failed"]), (0, ["test", "start"], None))
        self.assertTrue(self.port_is_free())
        self.assertNotIn("Not finished yet", readme)

    def test_a_failing_command_is_named_with_its_error_and_nothing_is_started(self):
        code, part, readme = self.check(test="raise SystemExit('2_tests_failed')")
        self.assertEqual((code, part["passed"], part["error"]), (1, [], "2_tests_failed"))
        self.assertIn("2_tests_failed", readme)
        self.assertIn("was made for this project", readme)
        # once fixed, the next check takes the notice out
        self.assertNotIn("2_tests_failed", self.check()[2])

    def test_an_app_that_does_not_start_is_named(self):
        code, part, readme = self.check(dev=["--die"])
        self.assertEqual((code, part["passed"]), (1, ["test"]))
        self.assertIn("it stopped: no database at", part["error"])
        self.assertIn("it stopped", readme)

    def test_a_port_in_use_is_not_taken_for_the_app(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", self.port))
            s.listen()
            code, part, _ = self.check()
        self.assertEqual(code, 1)
        self.assertIn("already in use", part["error"])

    def test_the_error_holds_no_home_folder_and_no_markup(self):
        line = stackpack._last_line(f"first\n\x1b[31merror in {Path.home()}/x `<b>`\x1b[0m\n\n")
        self.assertEqual(line, "error in ~/x b")

    def test_check_needs_a_yes(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(stackpack.main(["check", "--profile", "x", "--out", "x", "--repo", "x"]), 2)

    def test_a_mise_pack_runs_with_its_own_tools(self):
        argv = stackpack._in_tools(MISE_PACK, ["mix", "test"])
        self.assertEqual(argv, ["mise", "exec", "erlang@28.1", "elixir@1.19.0-otp-28", "--", "mix", "test"])


class Readme(unittest.TestCase):
    def test_every_layout_names_the_missing_part_as_typed(self):
        named = "the backend app (Hono on Bun)."
        for layout, where in (("apps", f"- `apps/backend/`: {named}"), ("backend", f"- This repo: {named}")):
            p = profile(layout)
            repo = p["repos"][0]
            text = generate.missing_parts(repo, p, generate.parts_of(repo, p), [])
            self.assertEqual(text, where)
            self.assertEqual(generate.named_repo(repo, p)["stack"], "Hono on Bun")

    def test_a_served_part_is_not_missing(self):
        p = profile("backend")
        self.assertEqual(generate.missing_parts(p["repos"][0], p, [("backend", "")], [(MISE_PACK, "")]), "")

    def test_the_run_steps_say_who_made_the_app(self):
        made = packs.Pack(MISE_PACK, ROOT)
        made.project = True
        repo = {"name": "demo", "path": "demo", "kind": "backend"}
        for pack, says in ((made, True), (packs.Pack(MISE_PACK, ROOT), False)):
            text = run_local.run_steps(repo, [("backend", "")], [(pack, "")], {}, [], False)
            self.assertEqual("was made by Claude for this project" in text, says)


if __name__ == "__main__":
    unittest.main()
