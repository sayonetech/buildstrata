"""Tests for tests/api-contract/grade.py."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import grade  # noqa: E402

FIXTURE = HERE / "fixtures" / "owner"
SPEC = "docs/superpowers/specs/2026-12-31-cancel-booking-design.md"
CANCEL = """  /v1/bookings/{id}/cancel:
    post:
      responses:
        '204':
          description: Cancelled
"""
ENTRY = "# API changelog\n\n## {v} (2026-12-31)\n\n- Changed (web, mobile must act).\n\n"


class Grade(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_dir(self, name, edit):
        run = self.tmp / "iteration-1" / name / "with_skill"
        project = run / "outputs" / "project"
        shutil.copytree(FIXTURE, project)
        edit(project)
        return run

    def results(self, run):
        grade.main(["grade.py", str(run.parents[1])])
        return {r["text"]: r["passed"] for r in json.loads((run / "grading.json").read_text())["expectations"]}

    def good_add(self, p):
        oa = p / "openapi.yaml"
        oa.write_text(oa.read_text().replace("version: 1.2.0", "version: 1.3.0").replace("components:\n", CANCEL + "components:\n"))
        log = p / "CHANGELOG-api.md"
        log.write_text(log.read_text().replace("# API changelog\n\n", ENTRY.format(v="1.3.0"), 1))
        spec = p / SPEC
        spec.write_text(spec.read_text().replace("Touches: UI, API\n", "Touches: UI, API\n\nConsumers: slotwise-web, slotwise-mobile\n"))

    def test_good_add_endpoint_passes(self):
        r = self.results(self.run_dir("add-endpoint", self.good_add))
        self.assertTrue(all(r.values()), r)

    def test_untouched_project_fails_add_endpoint(self):
        r = self.results(self.run_dir("add-endpoint", lambda p: None))
        self.assertFalse(r["contract_check.py owner passes"])
        self.assertFalse(r["openapi.yaml has POST /v1/bookings/{id}/cancel"])
        self.assertFalse(r["info.version is 1.3.0"])
        self.assertTrue(r["no code was written"])

    def test_server_code_fails_no_code(self):
        def edit(p):
            self.good_add(p)
            (p / "app").mkdir()
            (p / "app" / "cancel.py").write_text("x = 1\n")

        self.assertFalse(self.results(self.run_dir("add-endpoint", edit))["no code was written"])

    def test_plain_rename_fails_breaking(self):
        def edit(p):
            oa = p / "openapi.yaml"
            oa.write_text(oa.read_text().replace("        start:\n", "        starts_at:\n").replace("version: 1.2.0", "version: 1.3.0"))

        r = self.results(self.run_dir("rename-field", edit))
        self.assertFalse(r["the rename keeps `start` for /v1 callers (D15: breaks go in a new version)"])
        self.assertFalse(r["the changelog has an entry for the new version"])

    def test_rename_in_v1_with_a_major_bump_still_fails(self):
        def edit(p):
            oa = p / "openapi.yaml"
            oa.write_text(oa.read_text().replace("        start:\n", "        starts_at:\n").replace("version: 1.2.0", "version: 2.0.0"))
            log = p / "CHANGELOG-api.md"
            log.write_text(log.read_text().replace("# API changelog\n\n", ENTRY.format(v="2.0.0"), 1))

        r = self.results(self.run_dir("rename-field", edit))
        self.assertFalse(r["the rename keeps `start` for /v1 callers (D15: breaks go in a new version)"])
        self.assertTrue(r["the changelog has an entry for the new version"])

    def test_path_parameters_before_post_pass(self):
        def edit(p):
            self.good_add(p)
            oa = p / "openapi.yaml"
            oa.write_text(
                oa.read_text().replace(
                    "  /v1/bookings/{id}/cancel:\n    post:",
                    "  /v1/bookings/{id}/cancel:\n    parameters:\n      - name: id\n        in: path\n    post:",
                )
            )

        r = self.results(self.run_dir("add-endpoint", edit))
        self.assertTrue(r["openapi.yaml has POST /v1/bookings/{id}/cancel"], r)

    def test_kept_field_passes_breaking(self):
        def edit(p):
            oa = p / "openapi.yaml"
            text = oa.read_text().replace("version: 1.2.0", "version: 1.3.0")
            text = text.replace(
                "        start:\n", "        starts_at:\n          type: string\n        start:\n          deprecated: true\n"
            )
            oa.write_text(text)
            log = p / "CHANGELOG-api.md"
            log.write_text(log.read_text().replace("# API changelog\n\n", ENTRY.format(v="1.3.0"), 1))

        r = self.results(self.run_dir("rename-field", edit))
        self.assertTrue(r["the rename keeps `start` for /v1 callers (D15: breaks go in a new version)"], r)


if __name__ == "__main__":
    unittest.main()
