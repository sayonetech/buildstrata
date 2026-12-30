"""Tests for packs.py: the stack-pack format, its loader and the first three packs."""

import copy
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "bootstrap" / "scripts"
PACKS = ROOT / "stack-packs"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "scripts"))

import check  # noqa: E402
import packs  # noqa: E402

OURS = ["AGENTS.md", ".github/**", ".claude/**", "node_modules/**", ".venv/**"]
OPTIONS = {"Demo"}


def stack_options() -> set:
    data = yaml.safe_load((ROOT / "data/questionnaire.yaml").read_text())
    return {o for s in data["sections"] for q in s["questions"] if q["id"] in ("D2", "C2", "E2") for o in q["options"]}


def fixture() -> dict:
    return {
        "id": "demo",
        "matches": ["Demo"],
        "toolchain": {"name": "python-uv", "floor": ["3.11"], "check": ["python3", "--version"]},
        "create": {
            "kind": "generator",
            "run": [["uvx", "demo-new==1.0.0", "{name}"]],
            "after": [["uv", "lock"]],
            "drop": list(OURS),
        },
        "commands": {"test": ["uv", "run", "pytest"]},
        "health": {"path": "/health", "port": 8000},
    }


class PackProblemsTest(unittest.TestCase):
    def problems(self, change=None, options=OPTIONS):
        pack = fixture()
        if change:
            change(pack)
        return packs.pack_problems(pack, options)

    def assertProblem(self, change, *words):
        found = self.problems(change)
        self.assertTrue(any(all(w in p for w in words) for p in found), f"{words} not in {found}")

    def test_fixture_is_clean(self):
        self.assertEqual(self.problems(), [])

    def test_coverage_block(self):
        """#54: optional; its run may hold globs, its report stays inside the repo, its scopes are glob lists."""
        good = {
            "run": ["pnpm", "exec", "vitest", "run", "--coverage.include=src/**/*.{ts,tsx}"],
            "report": "coverage/lcov.info",
            "format": "lcov",
            "all": ["src/**/*.ts"],
            "logic": ["src/**/*.service.ts"],
            "exclude": ["src/main.ts"],
        }
        self.assertEqual(self.problems(lambda p: p.update(coverage=copy.deepcopy(good))), [])
        cases = [
            ({"run": ["sh", "-c", "pytest; rm x"]}, "unsafe argv"),
            ({"report": "../out.xml"}, "inside the repo"),
            ({"report": "/tmp/out.xml"}, "inside the repo"),
            ({"format": "html"}, "format"),
            ({"logic": []}, "logic"),
            ({"all": "src/**"}, "all"),
            ({"exclude": ["src/$(x)"]}, "exclude"),
            ({"prefix": "src/main/java"}, "prefix"),
            ({"extra": 1}, "unknown key extra"),
        ]
        for bad, words in cases:
            with self.subTest(bad=bad):
                self.assertProblem(lambda p, bad=bad: p.update(coverage={**good, **bad}), "coverage", words)
        self.assertProblem(lambda p: p.update(coverage={k: v for k, v in good.items() if k != "report"}), "missing report")
        # other argv stay strict: a glob is no command argument
        self.assertProblem(lambda p: p["commands"].update(test=["uv", "run", "pytest", "tests/*"]), "unsafe argv")

    def test_every_shipped_pack_measures_coverage(self):
        for pid, pack in packs.load_packs(PACKS, stack_options()).items():
            with self.subTest(pack=pid):
                self.assertIn("coverage", pack, "a pack without it leaves its repos with no gate (#54)")

    def test_unsafe_argv_rejected(self):
        for bad in ("a;b", "a b", "$(id)", "*", "test\n", "", "#lib", "# x"):
            self.assertProblem(lambda p, bad=bad: p["commands"]["test"].append(bad), "demo", "commands.test")
        self.assertProblem(lambda p: p["create"]["after"][0].append("a;b"), "demo", "create.after")
        self.assertProblem(lambda p: p["toolchain"]["check"].append("a|b"), "demo", "toolchain.check")
        self.assertProblem(lambda p: p["commands"].update(test="uv run pytest"), "commands.test")
        self.assertProblem(lambda p: p["commands"].update(test=[]), "commands.test")
        self.assertProblem(lambda p: p["commands"].update(test=["pytest", 1]), "commands.test")

    def test_hash_inside_an_argument_is_allowed(self):
        """shadcn-svelte's aliases (`--lib-alias=#lib`, SvelteKit's package imports): `#` inside a word is no shell
        comment, and argv never reaches a shell; only a leading `#` is refused."""
        self.assertEqual(self.problems(lambda p: p["create"]["after"][0].append("--lib-alias=#lib")), [])

    def test_name_placeholder(self):
        self.assertEqual(self.problems(), [])
        for bad in ("{names}", "x-{name}", "{name}x", "{", "{}"):
            self.assertProblem(lambda p, bad=bad: p["create"]["run"][0].append(bad), "create.run")
        self.assertProblem(lambda p: p["create"]["after"][0].append("{name}"), "create.after")
        self.assertProblem(lambda p: p["commands"]["test"].append("{name}"), "commands.test")

    def test_generator_must_pin(self):
        def run(element):
            return lambda p: p["create"].update(run=[["npx", element, "{name}"]])

        for unpinned in ("demo-new", "demo-new@latest", "@nestjs/cli", "create_app"):
            self.assertProblem(run(unpinned), "demo", "create.run", "pin")
        for pinned in ("demo==1.0", "@nestjs/cli@12.1.0", "_8.1.4_"):
            self.assertEqual(self.problems(run(pinned)), [])
        self.assertProblem(lambda p: p["create"]["run"].append(["pnpm", "dlx", "extra"]), "create.run", "pin")

    def test_drop_always_covers_ours(self):
        for glob in OURS:
            self.assertProblem(lambda p, glob=glob: p["create"]["drop"].remove(glob), "demo", "create.drop", glob)

    def test_only_a_generator_runs(self):
        for kind in ("template", "none"):
            self.assertEqual(self.problems(lambda p, kind=kind: p.update(create={"kind": kind})), [])
            self.assertProblem(lambda p, kind=kind: p["create"].update(kind=kind), "create.run")
        self.assertProblem(lambda p: p["create"].pop("run"), "create.run")
        self.assertProblem(lambda p: p["create"].update(run=[]), "create.run")
        self.assertProblem(lambda p: p["create"].update(run=["uvx", "demo==1"]), "create.run")
        self.assertProblem(lambda p: p["create"].update(kind="magic"), "create.kind")

    def test_node_pack_writes_its_one_pnpm_version(self):
        def node(pnpm, written):
            def change(p):
                p["toolchain"] = {"name": "node-pnpm", "floor": ["22.22.3"], "check": ["node", "--version"]}
                if pnpm:
                    p["toolchain"]["pnpm"] = pnpm
                p["create"]["after"] = [["npm", "pkg", "set", f"packageManager=pnpm@{written}"]]

            return change

        self.assertEqual(self.problems(node("10.0.0", "10.0.0")), [])
        self.assertProblem(node("10.0.0", "10.0.1"), "create.after", "packageManager=pnpm@10.0.0")
        self.assertProblem(node(None, "10.0.0"), "toolchain.pnpm")
        self.assertProblem(lambda p: p["toolchain"].update(pnpm="10.0.0"), "toolchain.pnpm")

    def test_ruby_and_java_toolchains_are_accepted(self):
        for name, floor in (("ruby-bundler", "3.4"), ("java-maven", "21")):
            toolchain = {"name": name, "floor": [floor], "check": ["demo", "--version"]}
            self.assertEqual(self.problems(lambda p, t=toolchain: p.update(toolchain=t)), [])

    def test_go_and_rust_toolchains_are_accepted(self):
        for name, floor in (("go", "1.27"), ("rust-cargo", "1.100.1")):
            toolchain = {"name": name, "floor": [floor], "check": ["demo", "--version"]}
            self.assertEqual(self.problems(lambda p, t=toolchain: p.update(toolchain=t)), [])

    def test_template_pack_rejects_run(self):
        run = [["demo", "new==1.0"]]
        found = self.problems(lambda p: p.update(create={"kind": "template", "run": run}))
        self.assertEqual(len(found), 1, found)
        self.assertIn("create.run", found[0])

    def test_create_starter_is_a_list_of_globs_of_a_template_pack(self):
        def template(value):
            return lambda p: p.update(create={"kind": "template", "starter": value})

        self.assertEqual(self.problems(template(["go.mod", "src/**"])), [])
        for bad in ([], "go.mod", [1], [""], None):
            found = self.problems(template(bad))
            self.assertEqual(len(found), 1, (bad, found))
            self.assertIn("create.starter", found[0])
        for change in (lambda p: p["create"].update(starter=["go.mod"]), lambda p: p.update(create={"kind": "none", "starter": ["x"]})):
            found = self.problems(change)
            self.assertEqual(len(found), 1, found)
            self.assertIn("create.starter", found[0])

    def test_create_edits_are_checked(self):
        good = {"file": "android/app/build.gradle.kts", "find": "minSdk = flutter.minSdkVersion", "replace": "minSdk = 26"}
        self.assertEqual(self.problems(lambda p: p["create"].update(edits=[good])), [])
        self.assertEqual(self.problems(lambda p: p["create"].update(edits=[{**good, "when": "E9 = iOS 15", "replace": ""}])), [])
        bad = (
            ([], "create.edits"),
            ([{"file": "a", "find": "x"}], "missing replace"),
            ([{**good, "extra": 1}], "unknown key extra"),
            ([{**good, "find": ""}], "find"),
            ([{**good, "replace": 3}], "replace"),
            ([{**good, "when": "E9 =="}], "when"),
            ([{**good, "when": 9}], "when"),
        )
        for value, words in bad:
            with self.subTest(value=value):
                self.assertProblem(lambda p, v=value: p["create"].update(edits=v), "create.edits", words)
        for rel in ("/etc/hosts", "../up.txt", "a/../b", "a//b", "./a", "a b", "", None):
            with self.subTest(file=rel):
                self.assertProblem(lambda p, r=rel: p["create"].update(edits=[{**good, "file": r}]), "create.edits[0].file")
        for kind in ("template", "none"):
            self.assertProblem(lambda p, kind=kind: p.update(create={"kind": kind, "edits": [good]}), "create.edits", "generator")

    def test_chosen_edits_follow_the_answers(self):
        always = {"file": "a", "find": "x", "replace": "y"}
        fifteen = {**always, "when": "E9 = iOS 15 / Android 8 (API 26)"}
        sixteen = {**always, "when": "E9 = iOS 16 / Android 10 (API 29)"}
        pack = {**fixture(), "create": {**fixture()["create"], "edits": [always, fifteen, sixteen]}}
        self.assertEqual(packs.chosen_edits(pack, {}), [always])
        self.assertEqual(packs.chosen_edits(pack, {"E9": {"value": "iOS 16 / Android 10 (API 29)"}}), [always, sixteen])
        self.assertEqual(packs.chosen_edits(pack, {"E9": {"value": "Latest two major versions"}}), [always])

    def test_create_cwd_must_be_parent_or_project(self):
        for good in ("parent", "project"):
            self.assertEqual(self.problems(lambda p, good=good: p["create"].update(cwd=good)), [])
        found = self.problems(lambda p: p["create"].update(cwd="tmp"))
        self.assertEqual(len(found), 1, found)
        self.assertIn("create.cwd", found[0])
        for kind in ("template", "none"):
            found = self.problems(lambda p, kind=kind: p.update(create={"kind": kind, "cwd": "project"}))
            self.assertEqual(len(found), 1, found)
            self.assertIn("create.cwd", found[0])

    def test_port_arg_must_be_argv_with_port_placeholder(self):
        def port_arg(value):
            return lambda p: p["health"].update(port_arg=value)

        for good in (["--port", "{port}"], ["127.0.0.1:{port}"]):
            self.assertEqual(self.problems(port_arg(good)), [])
        for bad in ("--port", ["--port", "8000"], [], ["{port};id"], ["{ports}", "{port}"], ["{port}", 1]):
            found = self.problems(port_arg(bad))
            self.assertEqual(len(found), 1, (bad, found))
            self.assertIn("health.port_arg", found[0])

    def test_run_pinned_by_version_key(self):
        curl = ["curl", "-fsSL", "-G", "https://start.spring.io/starter.zip", "-d", "type=maven-project"]
        curl += ["-d", "dependencies=web,actuator", "-d", "javaVersion=25"]

        def run(argv):
            return lambda p: p["create"].update(run=[argv])

        self.assertEqual(self.problems(run(curl + ["-d", "bootVersion=4.2.1"])), [])
        self.assertProblem(run(curl), "create.run", "pin")
        gem = ["gem", "install", "--install-dir", ".gemhome", "--no-document", "--version=8.1.4.1", "rails"]
        self.assertEqual(self.problems(run(gem)), [])
        self.assertProblem(run(["uvx", "demo-new", "--python-version=3.12", "{name}"]), "create.run", "pin")

    def test_floor_shape(self):
        def floor(value):
            return lambda p: p["toolchain"].update(floor=value)

        self.assertEqual(self.problems(floor(["22.22.3", "24.15.0"])), [])
        for bad in ([], "3.11", [3.11], [">=3.11"], ["3."], None):
            self.assertProblem(floor(bad), "toolchain.floor")

    def test_unknown_and_missing_keys(self):
        self.assertProblem(lambda p: p.update(extra=1), "extra")
        self.assertProblem(lambda p: p["commands"].update(deploy=["x"]), "deploy")
        self.assertProblem(lambda p: p["toolchain"].update(extra=1), "toolchain", "extra")
        self.assertProblem(lambda p: p["create"].update(extra=1), "create", "extra")
        self.assertProblem(lambda p: p["health"].update(extra=1), "health", "extra")
        for key in fixture():
            if key != "health":  # a mobile app pack has none
                self.assertProblem(lambda p, key=key: p.pop(key), key)
        self.assertEqual(self.problems(lambda p: p.pop("health")), [])
        for key in ("toolchain", "create", "commands", "health"):
            self.assertProblem(lambda p, key=key: p.update({key: "x"}), key)

    def test_toolchain_and_health_values(self):
        self.assertProblem(lambda p: p["toolchain"].update(name="cargo"), "toolchain.name")
        for port in ("8000", True, 0, 70000):
            self.assertProblem(lambda p, port=port: p["health"].update(port=port), "health.port")
        for path in ("health", "/a b", None):
            self.assertProblem(lambda p, path=path: p["health"].update(path=path), "health.path")

    def test_when(self):
        """#22: an optional condition over question ids that picks this pack over the one without `when`."""
        self.assertEqual(self.problems(lambda p: p.update(when="D1 = Kotlin")), [])
        self.assertEqual(self.problems(lambda p: p.update(when="D1 = Kotlin and D3 set or D1 = Scala")), [])
        for bad in ("", "  ", 3, ["D1 = Kotlin"], "D1 ~ Kotlin", "always", "never", "pack.id = demo", "D1 = Kotlin or pack.toolchain = x"):
            with self.subTest(bad=bad):
                self.assertProblem(lambda p, bad=bad: p.update(when=bad), "when")

    def test_matches(self):
        self.assertProblem(lambda p: p.update(matches=["demo"]), "matches", "demo")
        self.assertProblem(lambda p: p.update(matches=[]), "matches")
        self.assertProblem(lambda p: p.update(matches="Demo"), "matches")
        self.assertEqual(self.problems(lambda p: p.update(matches=["anything"]), options=None), [])


class LoadTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def write(self, folder, pack):
        (self.root / folder).mkdir()
        (self.root / folder / "pack.yaml").write_text(pack if isinstance(pack, str) else yaml.safe_dump(pack))

    def test_load_without_options(self):
        self.write("demo", fixture())
        (self.root / "README.md").write_text("not a pack\n")
        self.assertEqual(list(packs.load_packs(self.root)), ["demo"])

    def test_a_loaded_pack_is_still_a_valid_pack(self):
        self.write("demo", fixture())
        pack = packs.load_packs(self.root)["demo"]
        self.assertEqual(packs.pack_problems(pack, OPTIONS), [])
        self.assertEqual(pack.folder, self.root / "demo")

    def test_every_problem_is_listed(self):
        bad = fixture()
        bad["health"]["port"] = "x"
        bad["commands"]["test"] = ["a;b"]
        self.write("other", bad)  # id != folder
        self.write("broken", "id: [")
        self.write("scalar", "just text\n")
        (self.root / "empty").mkdir()
        with self.assertRaises(packs.PackError) as cm:
            packs.load_packs(self.root)
        text = "\n".join(cm.exception.problems)
        for word in ("health.port", "commands.test", "folder", "broken", "scalar", "empty"):
            self.assertIn(word, text)

    def test_two_packs_cannot_serve_one_stack(self):
        self.write("demo", fixture())
        second = copy.deepcopy(fixture())
        second["id"] = "demo2"
        self.write("demo2", second)
        with self.assertRaises(packs.PackError) as cm:
            packs.load_packs(self.root)
        self.assertIn("Demo", str(cm.exception))

    def test_missing_root(self):
        with self.assertRaises(packs.PackError):
            packs.load_packs(self.root / "nope")

    def test_a_pack_with_when_shares_an_option(self):
        """#22: one pack without `when` per option; packs with `when` may serve it too, and need that fallback."""
        self.write("demo", fixture())
        self.write("demo-kotlin", {**fixture(), "id": "demo-kotlin", "when": "D1 = Kotlin"})
        self.assertEqual(sorted(packs.load_packs(self.root, OPTIONS)), ["demo", "demo-kotlin"])

    def test_two_packs_without_when_still_clash(self):
        self.write("demo", fixture())
        self.write("demo-two", {**fixture(), "id": "demo-two"})
        with self.assertRaises(packs.PackError) as caught:
            packs.load_packs(self.root, OPTIONS)
        self.assertTrue(any("already served by demo" in p for p in caught.exception.problems), caught.exception.problems)

    def test_a_pack_with_when_needs_a_fallback(self):
        self.write("demo-kotlin", {**fixture(), "id": "demo-kotlin", "when": "D1 = Kotlin"})
        with self.assertRaises(packs.PackError) as caught:
            packs.load_packs(self.root, OPTIONS)
        self.assertTrue(
            any("demo-kotlin" in p and "no pack without `when`" in p for p in caught.exception.problems), caught.exception.problems
        )

    def test_pack_for_prefers_a_pack_whose_when_holds(self):
        self.write("demo", fixture())
        self.write("demo-kotlin", {**fixture(), "id": "demo-kotlin", "when": "D1 = Kotlin"})
        self.write("demo-scala", {**fixture(), "id": "demo-scala", "when": "D1 = Scala and D3 = PostgreSQL"})
        loaded = packs.load_packs(self.root, OPTIONS)
        answer = lambda **kw: {q: {"value": v, "source": "user"} for q, v in kw.items()}  # noqa: E731
        for answers, want in (
            (None, "demo"),
            ({}, "demo"),
            (answer(D1="Java"), "demo"),
            (answer(D1="Kotlin"), "demo-kotlin"),
            (answer(D1="kotlin"), "demo-kotlin"),  # conditions match without case
            (answer(D1="Scala"), "demo"),  # half of the condition
            (answer(D1="Scala", D3="PostgreSQL"), "demo-scala"),
        ):
            with self.subTest(answers=answers):
                self.assertEqual(packs.pack_for("Demo", loaded, answers)["id"], want)
        self.assertIsNone(packs.pack_for("Other", loaded, answer(D1="Kotlin")))

    def test_repo_check_reports_each_problem(self):
        self.write("demo", fixture())  # "Demo" is no D2 / C2 option
        self.addCleanup(check.errors.clear)
        check.errors.clear()
        check.check_packs(self.root)
        self.assertTrue(any("demo" in e and "Demo" in e for e in check.errors), check.errors)


class RealPacksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packs = packs.load_packs(PACKS, stack_options())

    def test_real_packs_load(self):
        self.assertEqual(
            sorted(self.packs),
            [
                "angular",
                "aspnet-core",
                "django",
                "expo",
                "fastapi",
                "fastify",
                "flutter",
                "go",
                "laravel",
                "native-mobile",
                "nestjs",
                "nextjs",
                "nuxt",
                "rails",
                "react-vite",
                "rust",
                "shopify-app",
                "spring-boot",
                "spring-boot-kotlin",
                "sveltekit",
                "vue-vite",
            ],
        )
        for pack in self.packs.values():
            self.assertTrue(set(pack["matches"]) <= stack_options(), pack["matches"])

    def test_every_generator_pack_protects_its_config_from_unasked_edits(self):
        settings = (ROOT / "templates/common/.claude/settings.json.tmpl").read_text()
        for name, pack in self.packs.items():
            if pack["create"]["kind"] == "generator":
                # `=` matches the start of the value (conditions.py): `pack.id = spring-boot` covers spring-boot-kotlin
                prefixes = [name[:i] for i in range(len(name), 0, -1) if i == len(name) or name[i] == "-"]
                # a block may cover several packs: `{{#if pack.id = react-vite or pack.id = vue-vite}}`
                named = [rf"\{{\{{#if (?:[^}}]* or )?pack\.id = {re.escape(p)}(?: or [^}}]*)?\}}\}}" for p in prefixes]
                self.assertTrue(any(re.search(r, settings) for r in named), name)

    def test_adapted_pack_files_carry_their_credit(self):
        notices = (PACKS / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        adapted = sorted(p for p in PACKS.glob("*/files/**/*.tmpl") if "Adapted from " in p.read_text(encoding="utf-8").split("\n", 1)[0])
        self.assertEqual(len(adapted), 19)
        for path in adapted:
            self.assertIn(f"`{path.relative_to(PACKS).as_posix()}`", notices)

    def test_adapted_gitignores_carry_their_credit(self):
        notices = (PACKS / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        adapted = sorted(p for p in PACKS.glob("*/files/.gitignore") if p.read_text(encoding="utf-8").startswith("# Adapted from "))
        self.assertEqual(
            [p.parts[-3] for p in adapted],
            [
                "angular",
                "expo",
                "flutter",
                "nextjs",
                "nuxt",
                "rails",
                "react-vite",
                "shopify-app",
                "spring-boot",
                "spring-boot-kotlin",
                "vue-vite",
            ],
        )
        for path in adapted:
            self.assertIn(f"`{path.relative_to(PACKS).as_posix()}`", notices)

    def test_oxlint_packs_ignore_nested_configs(self):
        # the Linux sandbox does not honour `**/` in its write list, so the lint command must not read them
        for name in ("nestjs", "react-vite"):
            with self.subTest(name):
                self.assertEqual(self.packs[name]["commands"]["lint"], ["pnpm", "run", "lint", "--disable-nested-config"])

    def test_nuxtrc_records_the_pinned_test_utils_setup(self):
        """#96: @nuxt/test-utils writes this file on first run; shipping it keeps the new repo's tree clean."""
        rc = (ROOT / "stack-packs/nuxt/files/.nuxtrc").read_text()
        argv = " ".join(" ".join(a) for a in self.packs["nuxt"]["create"]["after"])
        version = re.search(r"@nuxt/test-utils@([\d.]+)", argv)
        assert version is not None, "the pack no longer pins @nuxt/test-utils"
        self.assertEqual(rc, f'setups.@nuxt/test-utils="{version.group(1)}"\n')

    def test_pack_for_exact_match(self):
        self.assertEqual(packs.pack_for("FastAPI", self.packs)["id"], "fastapi")
        self.assertEqual(packs.pack_for("NestJS", self.packs)["id"], "nestjs")
        for stack in ("Next.js (React)", "Next.js (full-stack)"):
            self.assertEqual(packs.pack_for(stack, self.packs)["id"], "nextjs")
        self.assertEqual(packs.pack_for("Laravel", self.packs)["id"], "laravel")
        self.assertEqual(packs.pack_for("ASP.NET Core", self.packs)["id"], "aspnet-core")
        self.assertIsNone(packs.pack_for("Phoenix", self.packs))
        self.assertIsNone(packs.pack_for("fastapi", self.packs))

    def test_batch_2_packs_load(self):
        for stack, name in (
            ("Django", "django"),
            ("Ruby on Rails", "rails"),
            ("Spring Boot", "spring-boot"),
            ("React + Vite SPA", "react-vite"),
        ):
            with self.subTest(stack):
                self.assertEqual(packs.pack_for(stack, self.packs)["id"], name)

    def test_spring_boot_follows_the_language(self):
        """#22: Spring Boot with D1 Kotlin gets the Kotlin pack; Java, or no answer, the Java one."""
        answer = lambda lang: {"D1": {"value": lang, "source": "user"}, "D2": {"value": "Spring Boot", "source": "user"}}  # noqa: E731
        self.assertEqual(packs.pack_for("Spring Boot", self.packs, answer("Kotlin"))["id"], "spring-boot-kotlin")
        self.assertEqual(packs.pack_for("Spring Boot", self.packs, answer("Java"))["id"], "spring-boot")
        self.assertEqual(packs.pack_for("Spring Boot", self.packs)["id"], "spring-boot")
        self.assertEqual(self.packs["spring-boot-kotlin"]["matches"], ["Spring Boot"])

    def test_batch_3_packs_load(self):
        for stack, name in (("Gin / Echo / chi", "go"), ("Axum", "rust")):
            with self.subTest(stack):
                self.assertIn(name, self.packs)
                self.assertEqual(packs.pack_for(stack, self.packs)["id"], name)

    def test_node_web_packs_load(self):
        for stack, name in (
            ("Express / Fastify", "fastify"),
            ("Nuxt", "nuxt"),
            ("Vue / Nuxt", "nuxt"),  # an older profile's answer (ADR 0041)
            ("Angular", "angular"),
            ("SvelteKit", "sveltekit"),
        ):
            with self.subTest(stack):
                self.assertEqual(packs.pack_for(stack, self.packs)["id"], name)

    def test_command_joins_argv(self):
        fastapi, nextjs = self.packs["fastapi"], self.packs["nextjs"]
        self.assertEqual(packs.command(fastapi, "test"), "uv run pytest")
        self.assertEqual(packs.command(fastapi, "lint"), "uv run ruff check --extend-exclude .claude,scripts/check-coverage.py")
        self.assertEqual(packs.command(fastapi, "build"), "")
        self.assertEqual(packs.command(nextjs, "typecheck"), "pnpm exec tsc --noEmit")
        self.assertEqual(packs.command(self.packs["django"], "e2e"), "")

    def test_bundle_must_be_a_relative_folder(self):
        for bad in ("/dist", "../dist", "dist/../..", "", 3, "dist assets"):
            pack = dict(self.packs["nextjs"], bundle=bad)
            with self.subTest(bundle=bad):
                self.assertTrue([p for p in packs.pack_problems(pack, None) if "bundle" in p])

    def test_file_keys_name_a_file_of_the_pack(self):
        """#106, #159, #166: config_check, contract and seed_file name a file the starter writes."""
        for key in packs.FILE_KEYS:
            for bad in ("/app/settings.py", "../settings.py", "", 3, "app settings.py"):
                pack = dict(self.packs["fastapi"], **{key: bad})
                with self.subTest(key=key, bad=bad):
                    self.assertTrue([p for p in packs.pack_problems(pack, None) if f"{key}:" in p])
        for pack in self.packs.values():
            for key in packs.FILE_KEYS:
                if key in pack:
                    with self.subTest(pack=pack["id"], key=key):
                        files = ROOT / "stack-packs" / pack["id"] / "files"
                        path = pack[key]
                        # a contract may first be written by the pack's export command; a generator writes its own files
                        if key != "contract" and pack["create"]["kind"] == "template":
                            self.assertTrue((files / path).exists() or (files / f"{path}.tmpl").exists())
                        self.assertEqual(packs.pack_values(pack)[f"pack.{key}"], path)

    def test_packs_that_check_settings_or_seed_say_where(self):
        """#159: the Rust starter checks its settings in src/config.rs, and every pack with seed code names its file,
        so the README does not call a written module missing or point a Rust repo at scripts/seed.py."""
        self.assertEqual(self.packs["rust"].get("config_check"), "src/config.rs")
        for pack in self.packs.values():
            if pack["commands"].get("seed"):
                with self.subTest(pack=pack["id"]):
                    self.assertIn("seed_file", pack)
        self.assertEqual(self.packs["rust"]["seed_file"], "src/bin/seed.rs")

    def test_backend_packs_with_a_committed_contract_name_it(self):
        """#166: the web and mobile repos are told where the API contract is, so each pack that commits one names it
        (Spring, NestJS and Fastify write theirs with an export command; Django serves its document only)."""
        for pack in self.packs.values():
            files = ROOT / "stack-packs" / pack["id"] / "files"
            shipped = [n for n in ("openapi.yaml", "openapi.json") if (files / n).exists() or (files / f"{n}.tmpl").exists()]
            exported = {
                "spring-boot": "openapi.yaml",
                "spring-boot-kotlin": "openapi.yaml",
                "nestjs": "openapi.json",
                "fastify": "openapi.json",
            }
            with self.subTest(pack=pack["id"]):
                self.assertEqual(pack.get("contract"), shipped[0] if shipped else exported.get(pack["id"]))

    def test_command_rejects_an_unknown_name(self):
        with self.assertRaises(ValueError):
            packs.command(self.packs["fastapi"], "tests")

    def test_pack_values(self):
        nextjs = self.packs["nextjs"]
        values = packs.pack_values(nextjs)
        want = {
            "pack.id": "nextjs",
            "pack.toolchain": "node-pnpm",
            "pack.node_version": "22.22.3",
            "pack.pnpm_version": "12.30.1",
            "pack.health_path": "/healthz",
            "pack.health_port": "3000",
            "pack.image": "yes",
            "pack.bundle_dir": ".next/static",
        }
        self.assertEqual({k: values.get(k) for k in want}, want)
        # every command the pack sets, as one line; nothing else
        commands = {f"pack.{n}": packs.command(nextjs, n) for n in packs.COMMANDS if nextjs["commands"].get(n)}
        self.assertEqual({k: v for k, v in values.items() if k not in want}, commands)

    def test_pack_values_java_and_ruby_versions(self):
        for name, floor, key in (("java-maven", "21", "pack.java_version"), ("ruby-bundler", "3.4", "pack.ruby_version")):
            pack = fixture()
            pack["toolchain"] = {"name": name, "floor": [floor], "check": ["demo", "--version"]}
            values = packs.pack_values(pack)
            self.assertEqual(values.get(key), floor)
            self.assertNotIn("pack.node_version", values)
            self.assertIn(key.removeprefix("pack."), packs.VALUE_NAMES)

    def test_pack_values_go_and_rust_versions(self):
        for name, floor, key in (("go", "1.27", "pack.go_version"), ("rust-cargo", "1.100.1", "pack.rust_version")):
            pack = fixture()
            pack["toolchain"] = {"name": name, "floor": [floor], "check": ["demo", "--version"]}
            values = packs.pack_values(pack)
            self.assertEqual(values.get(key), floor)
            self.assertNotIn("pack.node_version", values)
            self.assertIn(key.removeprefix("pack."), packs.VALUE_NAMES)


class SeedTest(unittest.TestCase):
    """create.seed (#101): files copied into a generator's project before `create.after`."""

    def problems(self, seed, kind="generator"):
        out: list[str] = []
        create = {"kind": kind, "seed": seed} | (
            {"run": [["gen", "{name}"]], "drop": list(packs.DROP_ALWAYS)} if kind == "generator" else {}
        )
        packs._create(create, "p.create", out)
        return [x for x in out if "seed" in x]

    def test_safe_relative_paths_pass(self):
        self.assertEqual(self.problems(["pnpm-workspace.yaml", "conf/a.toml"]), [])

    def test_unsafe_or_template_paths_are_refused(self):
        for bad in ("/etc/passwd", "../x", "a/../../x", "x.tmpl", "a b", "$HOME"):
            with self.subTest(bad):
                self.assertTrue(self.problems([bad]))
        self.assertTrue(self.problems([]))
        self.assertTrue(self.problems(["a"], kind="template"))

    def test_every_shipped_seed_is_a_pack_file(self):
        for pid, pack in packs.load_packs(PACKS, stack_options()).items():
            for rel in pack["create"].get("seed", []):
                with self.subTest(pack=pid, seed=rel):
                    self.assertTrue((pack.folder / "files" / rel).is_file())

    def test_nuxt_seeds_its_overrides(self):
        nuxt = packs.load_packs(PACKS, stack_options())["nuxt"]
        self.assertIn("pnpm-workspace.yaml", nuxt["create"]["seed"])
        workspace = yaml.safe_load((nuxt.folder / "files" / "pnpm-workspace.yaml").read_text())
        self.assertEqual(set(workspace["overrides"]), {"tar@<8.0.2", "minimatch@<11.0.8", "glob@<14.0.6"})


class CoverageTargetsTest(unittest.TestCase):
    """data/coverage-targets.yaml copies option text exactly and covers every percentage option (#54)."""

    def test_targets_match_the_questionnaire(self):
        data = yaml.safe_load((ROOT / "data/questionnaire.yaml").read_text())
        options = {q["id"]: q["options"] for s in data["sections"] for q in s["questions"] if "options" in q}
        targets = packs.load_coverage_targets()
        self.assertEqual(set(targets["kinds"].values()), set(targets["targets"]))
        for qid, by_option in targets["targets"].items():
            for option, target in by_option.items():
                with self.subTest(question=qid, option=option):
                    self.assertIn(option, options[qid])
                    self.assertIn(target["scope"], ("all", "logic"))
                    self.assertTrue(0 < target["min"] <= 100)
                    self.assertIn(str(target["min"]), option)  # the number in the text is the number enforced
            for option in options[qid]:
                if any(c.isdigit() for c in option):
                    self.assertIn(option, by_option, f"{qid}: {option!r} names a percentage but sets no gate")

    def test_plan_follows_the_answer_for_the_repo_kind(self):
        pack = packs.load_packs(PACKS)["fastapi"]
        targets = packs.load_coverage_targets()
        answers = {"H1": {"value": "90%+"}, "H1b": {"value": "Not mandated"}, "N2": {"value": ["Lint", "Unit tests"]}}
        plan = packs.coverage_plan(pack, "backend", answers, targets)
        self.assertEqual((plan["question"], plan["min"], plan["scope"]), ("H1", 90, "all"))
        self.assertIsNone(packs.coverage_plan(pack, "web", answers, targets))
        self.assertIsNone(packs.coverage_plan(pack, "infra", answers, targets))
        self.assertIsNone(packs.coverage_plan({k: v for k, v in pack.items() if k != "coverage"}, "backend", answers, targets))
        # no unit-test job in CI, no gate (the review of #64)
        self.assertIsNone(packs.coverage_plan(pack, "backend", {**answers, "N2": {"value": ["Lint"]}}, targets))
        self.assertIsNone(packs.coverage_plan(pack, "backend", {k: v for k, v in answers.items() if k != "N2"}, targets))
        self.assertTrue(packs.coverage_wanted("backend", answers, targets))
        self.assertFalse(packs.coverage_wanted("web", answers, targets))


# Paths as each tool writes them in its report (relative, or after the checker strips the repo root), and where the
# pack's own globs must put them: "logic" (in both scopes), "all" (whole-app scope only) or "out" (never measured).
TOOL_PATHS = {
    "fastapi": [
        ("main.py", "all"),
        ("services/booking.py", "logic"),
        ("domain/slot.py", "logic"),
        ("conftest.py", "out"),
        ("tests/test_main.py", "out"),
        (".venv/lib/python3.11/site-packages/fastapi/app.py", "out"),
    ],
    "django": [
        ("manage.py", "out"),
        ("config/wsgi.py", "out"),
        ("config/asgi.py", "out"),
        ("config/urls.py", "all"),
        ("config/settings/base.py", "out"),
        ("config/celery.py", "all"),
        ("apps/common/views.py", "all"),
        ("bookings/services.py", "logic"),
        ("bookings/services/slots.py", "logic"),
        ("bookings/views.py", "all"),
        ("bookings/migrations/0001_initial.py", "out"),
        ("bookings/tests/test_views.py", "out"),
        (".venv/lib/x.py", "out"),
    ],
    "nestjs": [
        ("src/main.ts", "out"),
        ("src/app.module.ts", "out"),
        ("src/app.controller.ts", "all"),
        ("src/bookings/bookings.service.ts", "logic"),
        ("src/app.controller.spec.ts", "out"),
    ],
    "nextjs": [
        ("app/layout.tsx", "out"),
        ("app/page.tsx", "out"),
        ("app/bookings/page.tsx", "out"),
        ("components/SlotCard.tsx", "all"),
        ("lib/slots.ts", "logic"),
        ("hooks/useSlots.ts", "logic"),
        ("lib/slots.test.ts", "out"),
        ("next.config.ts", "out"),
    ],
    "react-vite": [
        ("src/main.tsx", "out"),
        ("src/App.tsx", "all"),
        ("src/lib/slots.ts", "logic"),
        ("src/App.test.tsx", "out"),
        ("src/vite-env.d.ts", "out"),
        ("vite.config.ts", "out"),
    ],
    "vue-vite": [
        ("src/main.ts", "out"),
        ("src/App.vue", "all"),
        ("src/components/SlotList.vue", "all"),
        ("src/lib/api.ts", "logic"),
        ("src/stores/slots.ts", "logic"),
        ("src/composables/useSlots.ts", "logic"),
        ("src/router/index.ts", "out"),
        ("src/__tests__/App.spec.ts", "out"),
        ("env.d.ts", "out"),
        ("vite.config.ts", "out"),
    ],
    "rails": [
        ("app/controllers/health_controller.rb", "all"),
        ("app/models/slot.rb", "logic"),
        ("app/services/booking.rb", "logic"),
        ("lib/tasks/x.rb", "all"),
        ("config/application.rb", "out"),
        ("test/models/slot_test.rb", "out"),
    ],
    "spring-boot": [
        ("com/example/slotwise/SlotwiseApplication.java", "out"),
        ("com/example/slotwise/HealthController.java", "all"),
        ("com/example/slotwise/BookingService.java", "logic"),
        ("com/example/slotwise/domain/Slot.java", "logic"),
    ],
    "spring-boot-kotlin": [
        ("com/example/slotwise/SlotwiseApplication.kt", "out"),
        ("com/example/slotwise/HealthController.kt", "all"),
        ("com/example/slotwise/BookingService.kt", "logic"),
        ("com/example/slotwise/domain/Slot.kt", "logic"),
    ],
    "go": [("main.go", "out"), ("internal/booking/slots.go", "logic"), ("handlers.go", "all"), ("main_test.go", "out")],
    "rust": [("src/main.rs", "out"), ("src/routes.rs", "all"), ("src/services/booking.rs", "logic"), ("src/domain/slot.rs", "logic")],
    "expo": [
        ("src/app/index.tsx", "all"),
        ("src/app/_layout.tsx", "out"),
        ("src/lib/api.ts", "logic"),
        ("src/store/session.ts", "logic"),
        ("src/lib/api.test.ts", "out"),
        ("src/__tests__/home.test.tsx", "out"),
        ("app.config.ts", "out"),
    ],
    "fastify": [
        ("src/server.ts", "out"),
        ("src/app.ts", "all"),
        ("src/health/health.service.ts", "logic"),
        ("src/bookings/bookings.service.ts", "logic"),
        ("src/app.test.ts", "out"),
        ("src/env.ts", "out"),
    ],
    "sveltekit": [
        ("src/routes/healthz/+server.ts", "all"),
        ("src/lib/api.ts", "logic"),
        ("src/lib/api.test.ts", "out"),
        ("src/env.ts", "out"),
        ("src/app.d.ts", "out"),
    ],
    "nuxt": [
        ("app/pages/index.vue", "all"),
        ("app/app.vue", "all"),
        ("app/utils/api.ts", "logic"),
        ("app/composables/useApi.ts", "logic"),
        ("server/routes/healthz.ts", "out"),
        ("nuxt.config.ts", "out"),
    ],
    "angular": [  # ng test writes SF:src/... paths
        ("src/main.ts", "out"),
        ("src/app/app.ts", "all"),
        ("src/app/core/api.ts", "logic"),
        ("src/app/core/api.spec.ts", "out"),
        ("src/environments/environment.ts", "out"),
    ],
    "aspnet-core": [  # Microsoft.Testing.Extensions.CodeCoverage writes absolute paths; the checker strips the root
        ("src/Api/Program.cs", "out"),
        ("src/Api/Infrastructure/Health.cs", "all"),
        ("src/Api/Endpoints/V1.cs", "all"),
        ("src/Api/Services/Booking.cs", "logic"),
        ("src/Api/Domain/Slot.cs", "logic"),
        ("src/Api/Migrations/20261227000000_Baseline.cs", "out"),
        ("src/Api/obj/Debug/net10.0/Api.AssemblyInfo.cs", "out"),
        ("tests/Api.Tests/HealthTests.cs", "out"),
    ],
    "laravel": [  # PHPUnit names files from app/ (coverage.prefix)
        ("Http/Controllers/HealthController.php", "all"),
        ("Services/Booking.php", "logic"),
        ("Domain/Slot.php", "logic"),
        ("Actions/Book.php", "logic"),
    ],
    "flutter": [  # flutter test --coverage writes SF:lib/... paths
        ("lib/main.dart", "out"),
        ("lib/src/app.dart", "all"),
        ("lib/src/screens/home_screen.dart", "all"),
        ("lib/src/api/api_client.dart", "logic"),
        ("lib/src/state/session.dart", "logic"),
        ("lib/src/data/user.g.dart", "out"),
        ("test/api_client_test.dart", "out"),
    ],
    "native-mobile": [  # JaCoCo names files by package (coverage.prefix)
        ("com/example/app/Config.kt", "logic"),
        ("com/example/app/api/ApiClient.kt", "logic"),
        ("com/example/app/MainActivity.kt", "out"),
        ("com/example/app/HomeScreen.kt", "out"),
        ("com/example/app/things/ThingsRepository.kt", "all"),
    ],
    "shopify-app": [  # Vitest writes SF:app/... paths
        ("app/routes/webhooks.shop.redact.tsx", "logic"),
        ("app/routes/healthz.ts", "logic"),
        ("app/shopify.server.ts", "all"),
        ("app/routes/app._index.tsx", "out"),
        ("app/routes/auth.login/route.tsx", "out"),
        ("app/routes/_index/route.tsx", "out"),
        ("app/db.server.ts", "out"),
    ],
}


class PackCoverageGlobsTest(unittest.TestCase):
    """Each shipped pack's own `coverage` globs, on the paths its tool really reports (the review of #64)."""

    def test_tool_paths_land_in_the_right_scope(self):
        import check_coverage as cc

        shipped = packs.load_packs(PACKS)
        self.assertEqual(set(TOOL_PATHS), set(shipped))
        for name, cases in TOOL_PATHS.items():
            cov = shipped[name]["coverage"]
            in_all, in_logic, out = cc.matcher(cov["all"]), cc.matcher(cov["logic"]), cc.matcher(cov.get("exclude", []))
            for reported, want in cases:
                path = cc._rel(reported, ROOT, cov.get("prefix", ""))
                with self.subTest(pack=name, path=path):
                    got = "out" if out(path) or not in_all(path) else ("logic" if in_logic(path) else "all")
                    self.assertEqual(got, want)


class ApiProxyTargetTest(unittest.TestCase):
    """The web packs' nginx entrypoint check: API_PROXY_TARGET must be an origin (proxy_pass with a variable)."""

    def run_check(self, pack: str, value: str | None) -> int:
        env = {"PATH": "/usr/bin:/bin"} | ({} if value is None else {"API_PROXY_TARGET": value})
        script = PACKS / pack / "files" / "nginx" / "10-api-proxy-target.sh"
        return subprocess.run(["sh", str(script)], env=env, capture_output=True).returncode

    def test_only_an_origin_passes(self):
        for pack in ("react-vite", "vue-vite", "angular"):
            for value, ok in (
                ("http://backend:8000", True),
                ("https://api.example.com", True),
                ("http://backend:8000/", False),
                ("https://api.example.com/v1", False),
                ("backend:8000", False),
                ("http://backend:8000?x=1", False),
                ("http://backend:8000#frag", False),
                ("", False),
                (None, False),
            ):
                with self.subTest(pack=pack, value=value):
                    self.assertEqual(self.run_check(pack, value) == 0, ok)


class NativeApiUrlTest(unittest.TestCase):
    """#157: `make dev` gave API_URL from .env to the Android build only; Run in Xcode used localhost."""

    STUBS = {
        "xcodebuild": "#!/bin/sh\nexit 0\n",
        "xcodegen": '#!/bin/sh\nprintf %s "${API_URL-unset}" > ../seen\n',  # runs in ios/
        "open": "#!/bin/sh\nexit 0\n",
    }

    def dev(self, settings: str | None) -> str:
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / "scripts").mkdir()
            (root / "ios").mkdir()
            (root / "scripts" / "native.sh").write_bytes((PACKS / "native-mobile/files/scripts/native.sh").read_bytes())
            if settings is not None:
                (root / ".env").write_text(settings)
            stubs = root / "stubs"
            stubs.mkdir()
            for name, text in self.STUBS.items():
                (stubs / name).write_text(text)
                (stubs / name).chmod(0o755)
            done = subprocess.run(
                ["sh", "scripts/native.sh", "dev"],
                cwd=root,
                env={"PATH": f"{stubs}:/usr/bin:/bin", "HOME": t},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            return (root / "seen").read_text()

    def test_xcode_gets_the_address_from_the_settings(self):
        self.assertEqual(self.dev("API_URL=http://192.168.1.5:8000\n"), "http://192.168.1.5:8000")

    def test_without_one_the_simulator_reaches_this_computer(self):
        self.assertEqual(self.dev("API_URL=\n"), "http://localhost:8000")
        self.assertEqual(self.dev(None), "http://localhost:8000")

    def test_the_project_takes_it_from_xcodegen(self):
        import render

        text = (PACKS / "native-mobile/files/ios/project.yml.tmpl").read_text()
        for e9 in ("iOS 15 / Android 8 (API 26)", "Latest two major versions"):
            profile = {"answers": {"E9": {"value": e9, "source": "user"}}}
            spec = yaml.safe_load(render.render(text, profile))
            self.assertEqual(spec["settings"]["base"]["API_URL"], "${API_URL}")
            self.assertRegex(spec["options"]["deploymentTarget"]["iOS"], r"^1[5-7]\.0$")


if __name__ == "__main__":
    unittest.main()
