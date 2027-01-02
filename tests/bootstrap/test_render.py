"""Tests for render.py: the template renderer used by generation."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "bootstrap" / "scripts"
sys.path.insert(0, str(SCRIPTS))

# Run from a git hook, git exports GIT_DIR, GIT_INDEX_FILE and more, pointing at this repo; a test's own `git init`
# would then act on this repo (#42). tests/run.sh clears them too; this covers a test file run on its own.
# GIT_EXEC_PATH is kept: git needs it to find its own programs.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

import render  # noqa: E402


def ans(*pairs, **extra):
    """ans("C1", "Yes", ...) -> profile with user answers and a project."""
    answers = {pairs[i]: {"value": pairs[i + 1], "source": "user"} for i in range(0, len(pairs), 2)}
    answers.update(extra)
    return {"project": {"name": "Demo App", "slug": "demo-app"}, "answers": answers}


class RenderTest(unittest.TestCase):
    def test_placeholder_prints_value(self):
        self.assertEqual(
            render.render("db={{D2}} for {{project.name}} ({{project.slug}})", ans("D2", "Postgres")), "db=Postgres for Demo App (demo-app)"
        )

    def test_multi_joined_with_comma_space(self):
        self.assertEqual(render.render("{{D3}}", ans("D3", ["A", "B", "C"])), "A, B, C")

    def test_other_prints_typed_text(self):
        p = ans("D2", {"x": 1})
        p["answers"]["D2"] = {"value": "Other", "other": "Cockroach", "source": "user"}
        self.assertEqual(render.render("{{D2}}", p), "Cockroach")
        p["answers"]["D2"] = {"value": ["A", "Other"], "other": "Z", "source": "user"}
        self.assertEqual(render.render("{{D2}}", p), "A, Z")

    def test_if_true_false_and_else(self):
        t = "{{#if C1 = Yes}}web{{else}}none{{/if}}"
        self.assertEqual(render.render(t, ans("C1", "Yes")), "web")
        self.assertEqual(render.render(t, ans("C1", "No")), "none")
        self.assertEqual(render.render("{{#if C1 = Yes}}web{{/if}}", ans("C1", "No")), "")

    def test_nested_if(self):
        t = "{{#if C1 = Yes}}a{{#if C2 = Yes}}b{{else}}c{{/if}}d{{else}}e{{/if}}"
        self.assertEqual(render.render(t, ans("C1", "Yes", "C2", "Yes")), "abd")
        self.assertEqual(render.render(t, ans("C1", "Yes", "C2", "No")), "acd")
        self.assertEqual(render.render(t, ans("C1", "No", "C2", "Yes")), "e")

    def test_tag_only_lines_leave_no_blank_line(self):
        t = "one\n{{#if C1 = Yes}}\ntwo\n{{else}}\nthree\n{{/if}}\nfour\n"
        self.assertEqual(render.render(t, ans("C1", "Yes")), "one\ntwo\nfour\n")
        self.assertEqual(render.render(t, ans("C1", "No")), "one\nthree\nfour\n")
        self.assertEqual(render.render("  {{#if C1 = Yes}}  \nx\n  {{/if}}", ans("C1", "Yes")), "x\n")

    def test_unanswered_placeholder_raises_with_template_and_id(self):
        with self.assertRaises(render.RenderError) as cm:
            render.render("{{ZZ9}}", ans(), name="README.md")
        self.assertIn("README.md", str(cm.exception))
        self.assertIn("ZZ9", str(cm.exception))

    def test_unconfirmed_prefill_counts_as_unanswered(self):
        p = ans()
        p["answers"]["R1"] = {"value": "x", "source": "prd"}
        with self.assertRaises(render.RenderError):
            render.render("{{R1}}", p)

    def test_placeholders_lists_ids_in_text_and_conditions(self):
        t = "{{D2}} {{project.slug}}\n{{#if C1 = Yes and D3 includes x}}\n{{E1}}\n{{/if}}"
        self.assertEqual(render.placeholders(t), {"D2", "project.slug", "C1", "D3", "E1"})

    def test_repo_placeholders_print_the_repo_and_need_one(self):
        repo = {"name": "demo-api", "kind": "backend", "stack": 'Rails "7" \\ $(x)'}
        self.assertEqual(render.render('"{{repo.stack|esc}}"', ans(), repo=repo), '"Rails \\"7\\" \\\\ $(x)"')
        self.assertEqual(render.render('"{{C2|esc}}"', ans("C2", 'a"b'), repo=repo), '"a\\"b"')
        for text in ("{{repo.stack|esc}}",):
            with self.assertRaises(render.RenderError, msg=text):
                render.render(text, ans())  # no repo given
        with self.assertRaises(render.RenderError):
            render.render("{{repo.stack}}", ans(), repo=repo)  # free text must be escaped
        self.assertEqual(render.placeholders("{{repo.stack|esc}} {{C2|esc}}"), {"repo.stack", "C2"})
        with self.assertRaises(render.RenderError):
            render.render("{{repo.kind}}", ans(), repo=repo)  # not a placeholder: nothing needs it

    def test_approved_date_prints_the_day_of_approved_at(self):
        import datetime

        p = ans()
        for value in ("2026-12-24T11:19:39Z", datetime.datetime(2026, 12, 24, 11, 19, 39, tzinfo=datetime.UTC)):
            with self.subTest(value=value):
                p["approved_at"] = value
                self.assertEqual(render.render("Date: {{approved.date}}", p), "Date: 2026-12-24")
        for missing in (None, "soon"):
            with self.subTest(missing=missing):
                p["approved_at"] = missing
                with self.assertRaises(render.RenderError) as cm:
                    render.render("{{approved.date}}", p, name="adr.md")
                self.assertIn("approved_at", str(cm.exception))
        self.assertIn("approved.date", render.placeholders("{{approved.date}}"))

    def test_esc_turns_every_control_and_non_ascii_character_into_a_u_escape(self):
        import yaml

        text = "a\x7fb\x85c\u2028d\u2603e\x1bf"
        out = render.render('v: "{{C2|esc}}"', ans("C2", text))
        self.assertTrue(out.isascii() and "\x7f" not in out and "\x1b" not in out, out)
        self.assertEqual(yaml.safe_load(out), {"v": text})

    def test_unbalanced_and_unknown_tags_raise(self):
        for bad in ("{{#if C1 = Yes}}x", "x{{/if}}", "{{else}}", "{{#if C1 = Yes}}{{else}}{{else}}{{/if}}", "{{foo bar}}"):
            with self.assertRaises(render.RenderError, msg=bad):
                render.render(bad, ans("C1", "Yes"))

    def test_github_actions_expressions_pass_through(self):
        t = "run: ${{ secrets.TOKEN }} {{C1}}"
        self.assertEqual(render.render(t, ans("C1", "Yes")), "run: ${{ secrets.TOKEN }} Yes")
        self.assertEqual(render.placeholders(t), {"C1"})

    def test_if_set(self):
        t = "{{#if C1 set}}x{{/if}}"
        self.assertEqual(render.render(t, ans("C1", "Yes")), "x")
        self.assertEqual(render.render(t, ans()), "")

    def test_pack_value_renders(self):
        self.assertEqual(render.render("{{pack.test}}", ans(), pack_values={"pack.test": "uv run pytest"}), "uv run pytest")
        self.assertEqual(render.render('"{{pack.test|esc}}"', ans(), pack_values={"pack.test": 'a"b'}), '"a\\"b"')
        self.assertEqual(render.placeholders("{{pack.health_port}}{{#if pack.lint set}}x{{/if}}"), {"pack.health_port", "pack.lint"})

    def test_pack_if_set(self):
        t = "{{#if pack.lint set}}x{{else}}y{{/if}}"
        self.assertEqual(render.render(t, ans()), "y")
        self.assertEqual(render.render(t, ans(), pack_values={"pack.lint": "ruff check"}), "x")
        self.assertEqual(render.render(t, ans("pack.lint", "typed into a profile")), "y")  # only the pack sets pack.*

    def test_pack_condition_compares_like_an_answer(self):
        t = "{{#if pack.toolchain = node and C1 = Yes}}n{{else}}p{{/if}}"
        self.assertEqual(render.render(t, ans("C1", "Yes"), pack_values={"pack.toolchain": "node-pnpm"}), "n")
        self.assertEqual(render.render(t, ans("C1", "Yes"), pack_values={"pack.toolchain": "python-uv"}), "p")

    def test_pack_value_missing_raises(self):
        for values in (None, {"pack.lint": "x"}):
            with self.subTest(values=values), self.assertRaises(render.RenderError) as cm:
                render.render("{{pack.test}}", ans(), name="Makefile", pack_values=values)
            self.assertIn("pack.test", str(cm.exception))

    def test_blank_result_is_empty_string_for_skip(self):
        self.assertEqual(render.render("{{#if C1 = Yes}}\nx\n{{/if}}\n", ans("C1", "No")).strip(), "")


class CheckTemplatesTest(unittest.TestCase):
    def test_templates_may_use_only_known_pack_names(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import check

        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "a.tmpl").write_text("{{pack.id}}{{pack.test}}{{#if pack.health_path set}}x{{/if}}{{pack.nope}}")
            check.errors.clear()
            self.addCleanup(check.errors.clear)
            check.check_templates(Path(d))
            self.assertEqual([e.rsplit(" ", 1)[1] for e in check.errors], ["pack.nope"], check.errors)

    def test_pack_files_are_checked_like_templates(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import check

        with tempfile.TemporaryDirectory() as d:
            templates, files = Path(d) / "templates", Path(d) / "stack-packs" / "demo" / "files"
            templates.mkdir()
            (files / "sub").mkdir(parents=True)
            (files / "ok.tmpl").write_text("{{pack.test}}{{#if pack.lint set}}x{{/if}}{{project.name}}")
            (files / "sub" / "bad.tmpl").write_text("{{pack.nope}}{{ZZ99}}{{repo.stack}}")
            (files / "open.tmpl").write_text("{{#if pack.lint set}}")
            check.errors.clear()
            self.addCleanup(check.errors.clear)
            check.check_templates(templates, files.parents[1])
            found = "\n".join(check.errors)
            for word in ("stack-packs/demo/files/sub/bad.tmpl", "pack.nope", "ZZ99", "repo.stack", "files/open.tmpl"):
                self.assertIn(word, found)
            self.assertNotIn("ok.tmpl", found)

    def test_git_ignored_files_in_pack_files_are_not_checked(self):
        """A build cache a tool leaves in a pack's files (a .gradle folder) is ignored by git and is not a
        template; the check skips it but still checks the rest."""
        import subprocess

        sys.path.insert(0, str(ROOT / "scripts"))
        import check

        with tempfile.TemporaryDirectory() as d:
            templates, files = Path(d) / "templates", Path(d) / "stack-packs" / "demo" / "files"
            templates.mkdir()
            (files / "android" / ".gradle").mkdir(parents=True)
            subprocess.run(["git", "init", "-q", d], check=True)
            (files / ".gitignore").write_text(".gradle/\n")
            (files / "android" / ".gradle" / "cache.lock").write_bytes(b"\x00\xdf\xff{{pack.nope}}")
            (files / "android" / "bad.tmpl").write_text("{{ZZ99}}")
            check.errors.clear()
            self.addCleanup(check.errors.clear)
            check.check_templates(templates, files.parents[1])
            found = "\n".join(check.errors)
            self.assertNotIn(".gradle", found)
            self.assertIn("ZZ99", found)

    def test_ask_if_may_not_use_pack_ids(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import check

        self.assertEqual(check.condition_problems("pack.test set", {}), ["references unknown question pack.test"])

    def test_template_naming_unknown_id_fails_check(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import check

        check.errors.clear()
        with tempfile.TemporaryDirectory() as d:
            tdir = Path(d)
            (tdir / "bad.md").write_text("{{ZZ9}}\n")
            (tdir / "good.md").write_text("{{project.name}} {{#if C1 = Yes}}{{D2}}{{/if}}\n")
            check.check_templates(tdir)
        self.assertEqual(len(check.errors), 1)
        self.assertIn("ZZ9", check.errors[0])
        check.errors.clear()

    def test_unescaped_repo_stack_fails_check(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import check

        check.errors.clear()
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "bad.yml").write_text('m: "x {{repo.stack}} y"\n')
            (Path(d) / "bad2.yml").write_text('m: "x {{ repo.stack }} y"\n')
            (Path(d) / "good.yml").write_text('m: "x {{repo.stack|esc}} y"\n')
            check.check_templates(Path(d))
        self.assertEqual(len(check.errors), 2, check.errors)
        self.assertTrue(all("|esc" in e for e in check.errors))
        check.errors.clear()

    def test_malformed_condition_fails_check(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import check

        check.errors.clear()
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "bad.md").write_text("{{#if C1 === Yes}}x{{/if}}\n")
            check.check_templates(Path(d))
        self.assertEqual(len(check.errors), 1)
        check.errors.clear()

    def test_missing_templates_folder_passes(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import check

        check.errors.clear()
        check.check_templates(Path("/nonexistent-templates-dir"))
        self.assertEqual(check.errors, [])


if __name__ == "__main__":
    unittest.main()
