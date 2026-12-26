"""The coverage check generated into each repo (issue #54): skills/bootstrap/scripts/check_coverage.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "bootstrap" / "scripts" / "check_coverage.py"
sys.path.insert(0, str(SCRIPT.parent))

import check_coverage as cc  # noqa: E402

COBERTURA = """<?xml version="1.0" ?>
<coverage version="7.18.0"><sources><source>/repo</source></sources><packages><package name="."><classes>
<class name="main.py" filename="main.py"><lines><line number="1" hits="1"/><line number="2" hits="1"/></lines></class>
<class name="booking.py" filename="services/booking.py"><lines>
<line number="1" hits="1"/><line number="2" hits="0"/><line number="3" hits="0"/><line number="4" hits="1"/></lines></class>
<class name="test_x.py" filename="tests/test_x.py"><lines><line number="1" hits="1"/></lines></class>
</classes></package></packages></coverage>"""

LCOV = """TN:
SF:{root}/src/hooks/useSlots.ts
DA:1,1
DA:2,0
end_of_record
SF:src/main.tsx
DA:1,0
end_of_record
SF:/elsewhere/node_modules/x.js
DA:1,0
end_of_record
"""

JACOCO = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<!DOCTYPE report PUBLIC "-//JACOCO//DTD Report 1.1//EN" "report.dtd"><report name="app">
<package name="com/example/app/service"><sourcefile name="SlotService.java">
<line nr="5" mi="0" ci="3" mb="0" cb="0"/><line nr="6" mi="2" ci="0" mb="0" cb="0"/></sourcefile></package>
<package name="com/example/app"><sourcefile name="AppApplication.java"><line nr="9" mi="3" ci="0" mb="0" cb="0"/></sourcefile></package>
</report>"""

GO = """mode: set
example.com/app/internal/slots/slots.go:5.20,7.2 2 1
example.com/app/internal/slots/slots.go:9.20,11.2 2 0
example.com/app/main.go:3.13,5.2 1 0
"""

SIMPLECOV = {
    "Minitest": {"coverage": {"{root}/app/models/slot.rb": {"lines": [None, 1, 0, None, 1]}}, "timestamp": 1},
    "Minitest-2": {"coverage": {"{root}/app/models/slot.rb": {"lines": [None, 0, 1, None, 0]}}, "timestamp": 1},
}


class CoverageCheckTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def cfg(self, fmt, report, text, **over):
        (self.root / report).parent.mkdir(parents=True, exist_ok=True)
        (self.root / report).write_text(text.replace("{root}", str(self.root)))
        cfg = {"min": 50, "scope": "all", "report": report, "format": fmt, "all": ["**/*"], "logic": ["services/**"], "exclude": []}
        return cc.validate({**cfg, **over}, "test")

    def run_check(self, cfg):
        lines = []
        code = cc.check(cfg, self.root, out=lines.append)
        return code, "\n".join(lines)

    def test_cobertura_counts_the_scope_and_leaves_out_excluded_files(self):
        cfg = self.cfg("cobertura", "coverage.xml", COBERTURA, all=["**/*.py"], exclude=["tests/**"], min=66)
        code, text = self.run_check(cfg)  # main.py 2/2, services/booking.py 2/4: 4 of 6 lines
        self.assertEqual(code, 0, text)
        self.assertIn("66.7% of 6 lines in 2 files", text)
        code, text = self.run_check({**cfg, "min": 67})
        self.assertEqual(code, 1, text)
        self.assertIn("is below the target", text)

    def test_the_logic_scope_measures_only_its_folders(self):
        cfg = self.cfg("cobertura", "coverage.xml", COBERTURA, scope="logic", min=51)
        code, text = self.run_check(cfg)
        self.assertEqual(code, 1, text)
        self.assertIn("50.0% of 4 lines in 1 files (services/**)", text)

    def test_lcov_paths_are_made_relative_and_files_outside_the_repo_are_ignored(self):
        cfg = self.cfg("lcov", "coverage/lcov.info", LCOV, all=["src/**/*.{ts,tsx}"], min=34)
        code, text = self.run_check(cfg)
        self.assertEqual(code, 1, text)  # 1 of 3 lines
        self.assertIn("33.3% of 3 lines in 2 files", text)
        self.assertNotIn("node_modules", text)

    def test_jacoco_package_paths_get_the_source_prefix(self):
        cfg = self.cfg(
            "jacoco",
            "target/site/jacoco/jacoco.xml",
            JACOCO,
            prefix="src/main/java/",
            all=["src/main/java/**/*.java"],
            exclude=["src/main/java/**/*Application.java"],
        )
        code, text = self.run_check(cfg)
        self.assertEqual(code, 0, text)
        self.assertIn("50.0% of 2 lines in 1 files", text)
        self.assertIn("src/main/java/com/example/app/service/SlotService.java", text)

    def test_go_counts_statements_without_the_module_path(self):
        (self.root / "go.mod").write_text("module example.com/app\n\ngo 1.27\n")
        cfg = self.cfg("go", "coverage.out", GO, all=["**/*.go"], exclude=["main.go", "**/*_test.go"])
        code, text = self.run_check(cfg)
        self.assertEqual(code, 0, text)
        self.assertIn("50.0% of 4 statements in 1 files", text)

    def test_go_keeps_two_blocks_on_one_line_apart(self):
        """Blocks are keyed by line and column, as go tool cover keys them (the review of #64)."""
        profile = "mode: set\nexample.com/app/main.go:3.10,3.20 1 1\nexample.com/app/main.go:3.22,3.30 2 0\n"
        files = cc.read_go(profile, Path("/nowhere"), "")
        self.assertEqual(sorted(files["example.com/app/main.go"].values()), [False, False, True])

    def test_simplecov_merges_its_runs_line_by_line(self):
        cfg = self.cfg("simplecov", "coverage/.resultset.json", json.dumps(SIMPLECOV), all=["app/**/*.rb"], min=100)
        code, text = self.run_check(cfg)  # lines 2, 3 and 5: each ran in one of the two runs
        self.assertEqual(code, 0, text)
        self.assertIn("100.0% of 3 lines in 1 files", text)

    def test_nothing_in_scope_passes_and_says_so(self):
        cfg = self.cfg("cobertura", "coverage.xml", COBERTURA, scope="logic", logic=["domain/**"], min=90)
        code, text = self.run_check(cfg)
        self.assertEqual(code, 0, text)
        self.assertIn("no code in scope yet (domain/**)", text)

    def test_a_missing_report_fails(self):
        cfg = cc.validate({"min": 80, "scope": "all", "report": "coverage.xml", "format": "cobertura", "all": ["**"]}, "t")
        code, text = self.run_check(cfg)
        self.assertEqual(code, 1)
        self.assertIn("no report at coverage.xml", text)

    def test_an_unreadable_report_and_a_bad_config_are_errors(self):
        cfg = self.cfg("cobertura", "coverage.xml", "<coverage><class", all=["**"])
        with self.assertRaises(cc.Bad):
            cc.check(cfg, self.root, out=lambda _: None)
        for bad in ({"format": "html"}, {"min": 0}, {"min": "80"}, {"scope": "everything"}, {"logic": []}, {"all": "src"}):
            with self.subTest(bad=bad), self.assertRaises(cc.Bad):
                cc.validate({"min": 80, "scope": "logic", "report": "r", "format": "lcov", "all": ["**"], "logic": ["a/**"], **bad}, "t")

    def test_globs(self):
        m = cc.matcher(["src/{hooks,lib}/**/*.{ts,tsx}", "*.py"])
        for path, want in [
            ("src/hooks/useX.ts", True),
            ("src/hooks/deep/a/b.tsx", True),
            ("src/lib/x.js", False),
            ("src/main.tsx", False),
            ("main.py", True),
            ("pkg/main.py", False),
        ]:
            with self.subTest(path=path):
                self.assertEqual(m(path), want)
        self.assertTrue(cc.matcher(["**/services.py"])("services.py"))
        self.assertTrue(cc.matcher(["**/services.py"])("bookings/services.py"))

    def test_the_command_line_reads_the_config_and_its_overrides(self):
        self.cfg("cobertura", "coverage.xml", COBERTURA)
        (self.root / ".buildstrata").mkdir()
        cfg = {
            "min": 90,
            "scope": "logic",
            "report": "coverage.xml",
            "format": "cobertura",
            "all": ["**/*.py"],
            "logic": ["services/**"],
            "exclude": ["tests/**"],
        }
        (self.root / ".buildstrata" / "coverage.json").write_text(json.dumps(cfg))

        def run(*args):
            return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], cwd=self.root, capture_output=True, text=True, timeout=60)

        self.assertEqual(run().returncode, 1)  # 50% of services/ against 90%
        self.assertEqual(run("--scope", "all", "--min", "60").returncode, 0)  # 4 of 6 lines
        bad = run("--min", "0")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("min must be", bad.stderr)


if __name__ == "__main__":
    unittest.main()
