"""Tests for skills/spec-template/scripts/spec_check.py (ADR 0049)."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "spec-template" / "scripts" / "spec_check.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(SCRIPT.parent))

from spec_check import check  # noqa: E402


def read(name):
    return (FIXTURES / name).read_text()


UI = read("complete-ui.md")


def without_section(text, heading):
    """Drop a '## heading' section up to the next '## ' heading."""
    lines = text.splitlines(keepends=True)
    out, skipping = [], False
    for line in lines:
        if line.startswith("## "):
            skipping = line.strip() == "## " + heading
        if not skipping:
            out.append(line)
    return "".join(out)


class CompleteSpecs(unittest.TestCase):
    def test_complete_specs_pass(self):
        for name in ("complete-ui.md", "complete-api.md", "complete-none.md"):
            with self.subTest(name=name):
                r = check(read(name))
                self.assertTrue(r["ok"], r["problems"])
                self.assertEqual(r["problems"], [])
        self.assertEqual(check(UI)["touches"], ["UI", "API"])
        self.assertEqual(check(read("complete-api.md"))["touches"], ["API", "data"])
        self.assertEqual(check(read("complete-none.md"))["touches"], ["none"])

    def test_result_has_the_stable_keys(self):
        r = check(UI)
        self.assertEqual(set(r), {"ok", "requirement", "touches", "criteria", "open", "problems"})
        self.assertEqual(set(r["criteria"][0]), {"id", "form", "text", "dropped"})

    def test_both_forms_are_recognised(self):
        crit = check(UI)["criteria"]
        self.assertEqual([c["id"] for c in crit], ["AC-1", "AC-2", "AC-3", "AC-4"])
        self.assertEqual([c["form"] for c in crit[:3]], ["gwt", "ears", "ears"])
        self.assertIn("soonest first", crit[0]["text"])


class Sections(unittest.TestCase):
    def test_each_missing_section_is_named(self):
        cases = {
            "Requirement": "no Requirement section",
            "Acceptance criteria": "no Acceptance criteria section",
            "Roles": "no Roles section",
            "Compliance": "no Compliance section",
            "States": "no States section (Touches: UI)",
            "Copy": "no Copy section (Touches: UI)",
        }
        for heading, problem in cases.items():
            with self.subTest(heading=heading):
                r = check(without_section(UI, heading))
                self.assertFalse(r["ok"])
                self.assertIn(problem, r["problems"])

    def test_ui_sections_not_needed_without_ui(self):
        r = check(read("complete-api.md"))
        self.assertTrue(r["ok"], r["problems"])

    def test_eval_plan_needed_with_ai(self):
        text = UI.replace("Touches: UI, API", "Touches: UI, AI")
        self.assertIn("no Eval plan section (Touches: AI)", check(text)["problems"])
        text += "\n## Eval plan\n\n50 sample questions; 45 must pass, scored by a person.\n"
        self.assertTrue(check(text)["ok"], check(text)["problems"])

    def test_numbered_and_decorated_headings(self):
        text = UI.replace("## Acceptance criteria", "## 3. Acceptance criteria").replace("## Roles", "### **Roles:**")
        r = check(text)
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(len(r["criteria"]), 4)


class Touches(unittest.TestCase):
    def test_touches_missing(self):
        r = check(UI.replace("Touches: UI, API\n", ""))
        self.assertIn("no Touches: line", r["problems"])
        self.assertEqual(r["touches"], [])

    def test_touches_unknown_value(self):
        r = check(UI.replace("Touches: UI, API", "Touches: UI, billing"))
        self.assertIn("unknown Touches: value billing", r["problems"])

    def test_touches_none_mixed(self):
        r = check(UI.replace("Touches: UI, API", "Touches: none, UI"))
        self.assertIn("Touches: none with other values", r["problems"])

    def test_touches_without_values(self):
        r = check(UI.replace("Touches: UI, API", "Touches:"))
        self.assertIn("Touches: line has no values", r["problems"])

    def test_touches_lower_case_is_canonicalised(self):
        r = check(UI.replace("Touches: UI, API", "Touches: ui, api"))
        self.assertEqual(r["touches"], ["UI", "API"])
        self.assertTrue(r["ok"], r["problems"])


class Requirement(unittest.TestCase):
    def test_requirement_ids_accepted(self):
        old = 'requirements R4: "A member sees'
        for line, rid in (
            ('requirements R4: "A member sees', "requirements R4"),
            ('REQ-7: "A member sees', "REQ-7"),
            ('PROJ-123: "A member sees', "PROJ-123"),
            ('Bug fix for #45: "A member sees', "#45"),
            (
                'See https://github.com/acme/app/issues/45: "A member sees',
                "https://github.com/acme/app/issues/45",
            ),
        ):
            with self.subTest(rid=rid):
                r = check(UI.replace(old, line))
                self.assertEqual(r["requirement"], rid)
                self.assertTrue(r["ok"], r["problems"])

    def test_requirement_without_id(self):
        r = check(UI.replace('requirements R4: "A member sees', "A member sees"))
        self.assertIsNone(r["requirement"])
        self.assertIn("Requirement names no id", r["problems"])


class Criteria(unittest.TestCase):
    def test_numbering_gap(self):
        r = check(UI.replace("- AC-2:", "- AC-5:"))
        self.assertIn("criteria numbered 1, 5, 3, 4, expected 1..4", r["problems"])

    def test_numbering_repeat(self):
        r = check(UI.replace("- AC-2:", "- AC-1:"))
        self.assertIn("criteria numbered 1, 1, 3, 4, expected 1..4", r["problems"])

    def test_no_criteria(self):
        text = UI.split("## Acceptance criteria")[0] + "## Acceptance criteria\n\nTBD.\n\n## States\n" + UI.split("## States")[1]
        self.assertIn("no acceptance criteria", check(text)["problems"])

    def test_dropped_criterion_keeps_its_number_and_skips_the_form_check(self):
        text = UI.replace(
            "- AC-4 (dropped: admins cancel through support): Given an admin, when they cancel a booking, then it is cancelled.",
            "- AC-4 (dropped: admins cancel through support)",
        )
        r = check(text)
        self.assertTrue(r["ok"], r["problems"])
        last = r["criteria"][-1]
        self.assertEqual((last["id"], last["dropped"], last["form"]), ("AC-4", True, None))

    def test_a_criterion_in_neither_form(self):
        r = check(UI.replace("The system shall hide bookings that ended more than 30 days ago.", "The page is fast."))
        self.assertIn("AC-2 is neither Given/When/Then nor an EARS sentence", r["problems"])
        self.assertIsNone(r["criteria"][1]["form"])

    def test_given_when_then_out_of_order(self):
        r = check(
            UI.replace(
                "Given a member with two upcoming bookings, when they open Bookings, then", "Then a member, when they open Bookings, given"
            )
        )
        self.assertIn("AC-1 is neither Given/When/Then nor an EARS sentence", r["problems"])

    def test_if_needs_then(self):
        r = check(
            UI.replace("If a booking has already started, then the system shall", "If a booking has already started, the system shall")
        )
        self.assertIn("AC-3 is neither Given/When/Then nor an EARS sentence", r["problems"])

    def test_emphasis_is_ignored(self):
        r = check(UI.replace("- AC-2: The system shall", "- **AC-2**: *The system* **shall**"))
        self.assertEqual(r["criteria"][1]["form"], "ears")
        self.assertTrue(r["ok"], r["problems"])

    def test_wrapped_criterion_is_one(self):
        text = UI.replace(
            "when they open Bookings, then they see both, soonest first.",
            "when they open Bookings,\n  then they see both, soonest first.",
        )
        r = check(text)
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(r["criteria"][0]["form"], "gwt")
        self.assertIn("soonest first", r["criteria"][0]["text"])
        self.assertEqual(len(r["criteria"]), 4)


class ReviewFindings(unittest.TestCase):
    """False passes found by skill-reviewer, 2026-12-30."""

    def test_unnumbered_bullet_among_criteria(self):
        r = check(UI.replace("- AC-2:", "- The list loads fast.\n- AC-2:"))
        self.assertIn("criterion not numbered: The list loads fast.", r["problems"])

    def test_criterion_written_as_a_paragraph(self):
        r = check(UI.replace("- AC-4 (dropped", "AC-4 (dropped"))
        self.assertIn("AC-4 is not a list item", r["problems"])

    def test_indented_sub_bullet_belongs_to_its_criterion(self):
        text = UI.replace("soonest first.", "soonest first.\n  - each row shows the class name")
        r = check(text)
        self.assertTrue(r["ok"], r["problems"])
        self.assertIn("class name", r["criteria"][0]["text"])

    def test_empty_sections_fail(self):
        text = UI.replace("- Member: sees and cancels their own bookings.\n- Admin: sees every booking, cancels none.\n", "")
        self.assertIn("empty Roles section", check(text)["problems"])

    def test_open_inside_a_line_fails(self):
        for line in ("- Many: Open: how many a page?", "> Open: how many a page?", "| Many | Open: how many? |"):
            with self.subTest(line=line):
                r = check(UI.replace("- Many: 20 a page, with Next and Previous.", line))
                self.assertFalse(r["ok"])
                self.assertTrue(r["open"])

    def test_open_in_inline_code_is_ignored(self):
        r = check(UI.replace("Confirm:", "Confirm (no `Open:` here):"))
        self.assertTrue(r["ok"], r["problems"])

    def test_loose_requirement_words_are_not_an_id(self):
        r = check(UI.replace('requirements R4: "A member sees', 'See the requirements file. Text is UTF-8. "A member sees'))
        self.assertIsNone(r["requirement"])
        self.assertIn("Requirement names no id", r["problems"])


class FinalReviewFindings(unittest.TestCase):
    """Found by the whole-branch review, 2026-12-30."""

    def test_criterion_indented_under_another_is_reported(self):
        r = check(UI.replace("- AC-4 (dropped", "  - AC-4 (dropped"))
        self.assertIn("AC-4 is not a top-level list item", r["problems"])

    def test_space_indented_list_still_counts(self):
        text = UI.replace("\n- AC-", "\n - AC-")
        r = check(text)
        self.assertEqual(len(r["criteria"]), 4)
        self.assertTrue(r["ok"], r["problems"])

    def test_dropped_after_a_colon(self):
        r = check(UI.replace("- AC-4 (dropped:", "- AC-4: (dropped:"))
        self.assertTrue(r["criteria"][-1]["dropped"])
        self.assertIsNone(r["criteria"][-1]["form"])

    def test_requirement_id_forms(self):
        old = 'requirements R4: "A member sees'
        for line, rid in (
            ('Requirements R4: "A member sees', "Requirements R4"),
            ('[REQ-7](docs/requirements/in-progress/REQ-7.md): "A member sees', "REQ-7"),
            ('"A member sees their bookings" (requirements R4). "A member sees', "requirements R4"),
            ('ID: REQ-7 - "A member sees', "REQ-7"),
        ):
            with self.subTest(line=line):
                r = check(UI.replace(old, line))
                self.assertEqual(r["requirement"], rid)

    def test_touches_line_first_under_requirement(self):
        text = UI.replace("Touches: UI, API\n", "").replace("## Requirement\n\n", "## Requirement\n\nTouches: UI, API\n\n")
        r = check(text)
        self.assertEqual(r["requirement"], "requirements R4")
        self.assertTrue(r["ok"], r["problems"])

    def test_nested_fences(self):
        example = "\n````markdown\n```\n- AC-9: junk\nOpen: inner\n```\n````\n"
        r = check(UI.replace("## States", example + "\n## States"))
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(len(r["criteria"]), 4)

    def test_byte_order_mark(self):
        with tempfile.TemporaryDirectory() as d:
            spec = Path(d) / "spec.md"
            spec.write_text("Touches: UI, API\n" + UI.replace("Touches: UI, API\n", ""), encoding="utf-8-sig")
            p = subprocess.run([sys.executable, "-I", str(SCRIPT), str(spec)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_more_heading_forms(self):
        text = UI.replace("## Acceptance criteria", "## 3.1 Acceptance criteria").replace("## Roles", "## `Roles`")
        self.assertTrue(check(text)["ok"], check(text)["problems"])

    def test_more_touches_forms(self):
        for line in ("- Touches: UI, API", "Touches: `UI`, `API`", "Touches: UI, API."):
            with self.subTest(line=line):
                r = check(UI.replace("Touches: UI, API", line))
                self.assertEqual(r["touches"], ["UI", "API"])
                self.assertTrue(r["ok"], r["problems"])


class PrReviewFindings(unittest.TestCase):
    """Minor findings from the PR #177 review, 2026-12-30."""

    def test_a_bare_hash_number_is_not_an_issue_id(self):
        r = check(UI.replace('requirements R4: "A member sees', 'Our #1 priority: "A member sees'))
        self.assertIsNone(r["requirement"])
        for line, rid in (
            ("Bug fix for #45.", "#45"),
            ("Fixes #45.", "#45"),
            ("#45: the button", "#45"),
            ("Login fails on Safari (#45):", "#45"),
            ("Bug fix [#45]", "#45"),
            ("Reported in #45.", "#45"),
        ):
            with self.subTest(line=line):
                self.assertEqual(check(UI.replace('requirements R4: "A member sees', line))["requirement"], rid)

    def test_wrapped_line_at_column_0(self):
        text = UI.replace("when they open Bookings, then they see both", "when they open Bookings,\nthen they see both")
        r = check(text)
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(r["criteria"][0]["form"], "gwt")

    def test_sub_heading_inside_criteria_is_not_joined(self):
        text = UI.replace("- AC-2:", "### Rules\n\n- AC-2:")
        r = check(text)
        self.assertTrue(r["ok"], r["problems"])
        self.assertNotIn("Rules", r["criteria"][0]["text"])

    def test_a_bare_requirement_id_opens_the_line(self):
        for line, rid in (
            ('R4: "A member sees', "R4"),
            ('- R12: "A member sees', "R12"),
            ('**R4**: "A member sees', "R4"),
            ('> R4: "A member sees', "R4"),
        ):
            with self.subTest(line=line):
                self.assertEqual(check(UI.replace('requirements R4: "A member sees', line))["requirement"], rid)
        for line in ("UTF-8 names: a member sees", "ISO-8601 dates: a member sees"):
            with self.subTest(line=line):
                self.assertIsNone(check(UI.replace('requirements R4: "A member sees', line))["requirement"])

    def test_ac_number_followed_by_a_dot_or_paren(self):
        for sep in (".", ")"):
            with self.subTest(sep=sep):
                r = check(UI.replace("- AC-1:", f"- AC-1{sep}", 1))
                self.assertTrue(r["ok"], r["problems"])
                self.assertEqual(r["criteria"][0]["id"], "AC-1")

    def test_notes_list_under_a_sub_heading_is_not_criteria(self):
        text = UI.replace("## States", "### Notes\n\n- ADR 0001 decides time.\n\n## States", 1)
        r = check(text)
        self.assertTrue(r["ok"], r["problems"])

    def test_lowercase_open_after_a_number_or_checkbox(self):
        for prefix in ("1. ", "2) ", "- [ ] "):
            with self.subTest(prefix=prefix):
                r = check(UI.replace("## Compliance", f"{prefix}open: how many bookings?\n\n## Compliance", 1))
                self.assertFalse(r["ok"])

    def test_repeated_acceptance_criteria_heading(self):
        text = UI.replace("## Roles", "## Acceptance criteria\n\nSee the list below.\n\n## Roles", 1)
        text = text.replace(
            "## Acceptance criteria\n\n- AC-1", "## Acceptance criteria\n\nSee below.\n\n## More\n\n## Acceptance criteria\n\n- AC-1", 1
        )
        r = check(text)
        self.assertEqual(len(r["criteria"]), 4)
        self.assertNotIn("no acceptance criteria", r["problems"])

    def test_ac_in_backticks_or_after_a_checkbox(self):
        for marker in ("- `AC-2`:", "- [ ] AC-2:", "- [x] AC-2:"):
            with self.subTest(marker=marker):
                r = check(UI.replace("- AC-2:", marker))
                self.assertTrue(r["ok"], r["problems"])
                self.assertEqual(r["criteria"][1]["id"], "AC-2")

    def test_lower_case_open_and_tbd(self):
        r = check(UI.replace("- Many: 20 a page, with Next and Previous.", "- open: how many a page?"))
        self.assertEqual(r["open"], ["open: how many a page?"])
        r = check(UI.replace("- Many: 20 a page, with Next and Previous.", "- Many: TBD"))
        self.assertIn("placeholder left: TBD", r["problems"])

    def test_later_section_is_allowed(self):
        r = check(UI + "\n## Later\n\n- What happens when a member leaves the gym.\n")
        self.assertTrue(r["ok"], r["problems"])


class OpenLines(unittest.TestCase):
    def test_open_lines_fail_and_are_listed(self):
        text = UI.replace("## Compliance", "Open: how many bookings fit on one page?\n\n- Open: who sees cancelled ones?\n\n## Compliance")
        r = check(text)
        self.assertFalse(r["ok"])
        self.assertEqual(r["open"], ["Open: how many bookings fit on one page?", "Open: who sees cancelled ones?"])
        self.assertIn("open point left: Open: how many bookings fit on one page?", r["problems"])


class TextHandling(unittest.TestCase):
    def test_fenced_examples_are_ignored(self):
        example = (
            "\n```markdown\n- AC-9: The system shall do x.\nOpen: an example question\nTouches: AI\n```\n\n~~~\n- AC-10: nonsense\n~~~\n"
        )
        text = UI.replace("## States", example + "\n## States")
        r = check(text)
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(len(r["criteria"]), 4)
        self.assertEqual(r["open"], [])

    def test_crlf_and_trailing_spaces(self):
        text = "\r\n".join(line + "  " for line in UI.splitlines())
        self.assertEqual(check(text), check(UI))


class Cli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True)

    def test_complete_spec_exits_0(self):
        p = self.run_cli(str(FIXTURES / "complete-ui.md"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(json.loads(p.stdout)["ok"])

    def test_broken_spec_exits_1_with_json(self):
        with tempfile.TemporaryDirectory() as d:
            spec = Path(d) / "spec.md"
            spec.write_text(without_section(UI, "Roles"))
            p = self.run_cli(str(spec))
        self.assertEqual(p.returncode, 1)
        out = json.loads(p.stdout)
        self.assertEqual(set(out), {"ok", "requirement", "touches", "criteria", "open", "problems"})
        self.assertIn("no Roles section", out["problems"])

    def test_bad_usage_exits_2(self):
        for args in ((), ("/no/such/spec.md",), ("a.md", "b.md")):
            with self.subTest(args=args):
                p = self.run_cli(*args)
                self.assertEqual(p.returncode, 2)
                self.assertEqual(p.stdout, "")
                self.assertTrue(p.stderr)


if __name__ == "__main__":
    unittest.main()
