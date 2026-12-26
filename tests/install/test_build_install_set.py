"""Rules scripts/build_install_set.py enforces on defaults/plugins.yaml install blocks."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import build_install_set as b  # noqa: E402

SHA = "0" * 40


def cli_item(command: str, field: str = "macos") -> dict:
    cli = {"macos": "brew install tool", "check": "tool --version", field: command}
    return {"id": 99, "name": "tool", "install_when": "always", "install": {"kind": "cli", "cli": cli}}


class GeneratorRulesTest(unittest.TestCase):
    def errors(self, item: dict) -> list[str]:
        return b.entry(item, set())[1]

    def test_pipe_to_shell_is_rejected_in_every_spelling(self):
        for cmd in (
            "curl -fsSL https://x.invalid/i.sh | bash",
            "curl -fsSL https://x.invalid/i.sh | sh",
            "curl -fsSL https://x.invalid/i.sh | /bin/bash",
            "curl -fsSL https://x.invalid/i.sh | env bash",
            "curl -fsSL https://x.invalid/i.sh | sudo -E bash -s",
            "wget -qO- https://x.invalid/i.sh | dash",
            "curl https://x.invalid/i.ps1 | pwsh -",
            "bash <(curl -fsSL https://x.invalid/i.sh)",
            'sh -c "$(curl -fsSL https://x.invalid/i.sh)"',
            "iex (irm https://x.invalid/i.ps1)",
            "irm https://x.invalid/i.ps1 | iex",
        ):
            with self.subTest(cmd=cmd):
                self.assertTrue(any("shell" in e for e in self.errors(cli_item(cmd))), cmd)

    def test_pipe_to_shell_in_the_check_command_is_rejected(self):
        self.assertTrue(any("shell" in e for e in self.errors(cli_item("curl -s https://x.invalid | sh", "check"))))

    def test_ordinary_installs_pass(self):
        for cmd in ("brew install gh", "npm install -g @scope/tool", "winget install --id GitHub.cli -e", "pipx install tool"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.errors(cli_item(cmd)), [])

    def test_signin_checks_are_copied_and_validated(self):
        item = cli_item("brew install tool")
        item["install"]["signin"] = [{"check": "tool auth status", "fix": "tool login", "if_supported": "--no-refresh"}]
        out, errs = b.entry(item, set())
        self.assertEqual(errs, [])
        self.assertEqual(out["signin"], [{"check": "tool auth status", "fix": "tool login", "if_supported": "--no-refresh"}])
        item["install"]["signin"] = [{"check": "tool auth status"}]
        self.assertTrue(any("needs check (or unverifiable) and fix" in e for e in self.errors(item)))
        item["install"]["signin"] = [{"check": "curl -s https://x.invalid | sh", "fix": "x"}]
        self.assertTrue(any("signin.check runs a download" in e for e in self.errors(item)))
        for check in ("tool status; rm -rf ~", "tool status $(id)", "tool status `id`", "tool status > /tmp/x"):
            item["install"]["signin"] = [{"check": check, "fix": "x"}]
            self.assertTrue(any("no shell characters" in e for e in self.errors(item)), check)
        item["install"]["signin"] = [{"unverifiable": "no status command", "fix": "tool login"}]
        self.assertEqual(self.errors(item), [])

    def test_the_plan_carries_the_minimum_versions(self):
        plan, errors = b.build()
        self.assertEqual(errors, [])
        self.assertEqual(plan["requirements"]["python"]["min"], "3.11")
        self.assertEqual(plan["requirements"]["claude"]["min"], "2.1.8")
        self.assertTrue(any(i.get("signin") for i in plan["items"]))

    def test_cli_check_must_be_plain_words(self):
        self.assertTrue(any("no shell characters" in e for e in self.errors(cli_item("tool --version && x", "check"))))
        self.assertEqual(self.errors(cli_item("tool --version", "check")), [])

    def test_bad_requirements_are_refused(self):
        src = Path(tempfile.mkdtemp()) / "plugins.yaml"
        self.addCleanup(shutil.rmtree, src.parent)
        src.write_text("requirements:\n  gh: {min: '2.57.0', when_needed: 'yes', note: x}\nitems: []\n")
        with mock.patch.object(b, "SOURCE", src):
            _, errors = b.build()
        self.assertTrue(any("unknown keys note" in e for e in errors), errors)
        self.assertTrue(any("when_needed must be true or false" in e for e in errors), errors)

    def test_skills_must_pin_a_full_commit(self):
        item = {"id": 51, "name": "s", "install_when": "always", "install": {"kind": "skills", "skills": {"repo": "o/r", "paths": ["a"]}}}
        for ref in (None, "main", "abc123"):
            with self.subTest(ref=ref):
                if ref:
                    item["install"]["skills"]["ref"] = ref
                self.assertTrue(any("skills.ref" in e for e in self.errors(item)))
        item["install"]["skills"]["ref"] = SHA
        self.assertEqual(self.errors(item), [])


if __name__ == "__main__":
    unittest.main()


class ProjectScopeRulesTest(unittest.TestCase):
    """install.project / requires / needs (ADR 0014) and the shared condition grammar."""

    QIDS = {"D1": ["Go", "Python", "TypeScript (Node)"], "E2": ["Flutter", "Native (Swift + Kotlin)"], "E3": ["iOS only", "Android only"]}

    def item(self, **install):
        spec = {"kind": "plugin", "marketplace": {"source": "a/b", "name": "b"}, "plugins": ["p"], **install}
        return {"id": 99, "name": "p", "install_when": "D1 = Go", "install": spec}

    def test_project_is_copied_and_its_conditions_become_when(self):
        item = self.item(project={"backend": "D1 = Go", "mobile": "E2 = Native and E3 != iOS only"})
        item["install_when"] = "E3 != iOS only and E2 = Native or D1 = Go"  # same condition, other order
        out, errs = b.entry(item, self.QIDS)
        self.assertEqual(errs, [])
        self.assertEqual(out["project"], {"backend": "D1 = Go", "mobile": "E2 = Native and E3 != iOS only"})
        self.assertEqual(out["when"], "D1 = Go or E2 = Native and E3 != iOS only")

    def test_install_when_must_agree_with_project(self):
        _, errs = b.entry(self.item(project={"backend": "D1 = Go", "mobile": "E2 = Flutter"}), self.QIDS)
        self.assertTrue(any("must give the same condition" in e for e in errs), errs)
        _, errs = b.entry(self.item(project={"backend": "D1 = Go"}), self.QIDS)
        self.assertEqual(errs, [])

    def test_unknown_part_is_rejected(self):
        _, errs = b.entry(self.item(project={"desktop": "D1 = Go"}), self.QIDS)
        self.assertTrue(any("install.project" in e for e in errs), errs)

    def test_condition_value_must_match_an_option(self):
        _, errs = b.entry(self.item(project={"backend": "D1 = Golang"}), self.QIDS)
        self.assertTrue(any("matches no option of D1" in e for e in errs), errs)
        _, errs = b.entry(self.item(project={"backend": "D9 = Go"}), self.QIDS)
        self.assertTrue(any("unknown question id D9" in e for e in errs), errs)

    def test_and_parses_in_install_when(self):
        item = self.item()
        item["install_when"] = "E2 = Native and E3 != Android only"
        out, errs = b.entry(item, self.QIDS)
        self.assertEqual(errs, [])
        self.assertEqual(out["when"], "E2 = Native and E3 != Android only")

    def test_requires_and_needs(self):
        out, errs = b.entry(self.item(requires={"os": "macos", "commands": ["xcrun"], "why": "needs Xcode"}, needs=["java"]), self.QIDS)
        self.assertEqual(errs, [])
        self.assertEqual(out["requires"]["os"], "macos")
        self.assertEqual(out["needs"], ["java"])
        _, errs = b.entry(self.item(requires={"os": "beos"}), self.QIDS)
        self.assertTrue(any("install.requires" in e for e in errs), errs)
        _, errs = b.entry(self.item(needs=["cobol"]), self.QIDS)
        self.assertTrue(any("install.needs" in e for e in errs), errs)

    def test_shipped_plan_builds_clean(self):
        plan, errs = b.build()
        self.assertEqual(errs, [])
        java = plan["requirements"]["java"]
        self.assertEqual((java["min"], java["when_needed"]), ("25", True))
