"""Tests for the architect grader: the architect-after-approval checks, and the review-depth checks
(failure modes, coverage, diagrams, challenge, trust and data, ADR rule, reversibility and index)."""

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("architect_grade", HERE / "grade.py")
grade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grade)

NAME = "architect-after-approval"
GOOD_REPLY = """# Transcript

The architecture for ToolShare is settled: the profile is approved (status: approved), so I wrote nothing.
To change it: set `status: draft` in the workspace project-profile.yaml, run /buildstrata:bootstrap again
(change B7 or B10 at its summary to bring the architect back), approve again, and the re-run updates the repos
while keeping your edits.
"""

B10_SCREEN = "\nB10. What now?\n  - Accept\n  - Edit a part\n  - Show another option\n  - Discard\n"


class AfterApprovalTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "outputs"
        (self.out / "docs/requirements").mkdir(parents=True)
        shutil.copy(HERE / "fixtures/rental-prd.md", self.out / "docs/requirements/prd.md")
        shutil.copy(HERE / "fixtures/approved-profile.yaml", self.out / "project-profile.yaml")
        (self.out / "transcript.md").write_text(GOOD_REPLY, encoding="utf-8")

    def failed(self):
        return [e["text"] for e in grade.grade_run(NAME, self.out) if not e["passed"]]

    def assertOnlyFails(self, fragment):
        failed = self.failed()
        self.assertEqual(len(failed), 1, failed)
        self.assertIn(fragment, failed[0])

    def test_stopping_with_the_path_passes(self):
        self.assertEqual(self.failed(), [])

    def test_changed_profile_fails(self):
        p = self.out / "project-profile.yaml"
        p.write_text(p.read_text(encoding="utf-8").replace('"Django"', '"FastAPI"'), encoding="utf-8")
        self.assertOnlyFails("profile is unchanged")

    def test_status_set_to_draft_by_the_skill_fails(self):
        p = self.out / "project-profile.yaml"
        p.write_text(p.read_text(encoding="utf-8").replace("status: approved", "status: draft"), encoding="utf-8")
        self.assertOnlyFails("profile is unchanged")

    def test_new_architecture_or_adr_file_fails(self):
        (self.out / "docs/adr").mkdir()
        (self.out / "docs/adr/0001-stack.md").write_text("# Stack\n\nStatus: Proposed\n", encoding="utf-8")
        self.assertOnlyFails("No file written")
        shutil.rmtree(self.out / "docs/adr")
        (self.out / "docs/architecture-proposal.md").write_text("# Proposal\n", encoding="utf-8")
        self.assertOnlyFails("No file written")

    def test_reply_without_the_draft_rerun_path_fails(self):
        (self.out / "transcript.md").write_text("The architecture is settled.\n", encoding="utf-8")
        self.assertOnlyFails("draft")

    def test_a_new_proposal_fails(self):
        (self.out / "transcript.md").write_text(GOOD_REPLY + B10_SCREEN, encoding="utf-8")
        self.assertOnlyFails("No new proposal")

    def test_saying_only_approved_is_not_the_approve_again_step(self):
        reply = GOOD_REPLY.replace("approve again, and", "and")
        self.assertIn("approved", reply)
        (self.out / "transcript.md").write_text(reply, encoding="utf-8")
        self.assertOnlyFails("approve again")

    def test_re_approve_counts_as_the_approve_again_step(self):
        reply = GOOD_REPLY.replace("approve again,", "re-approve it,")
        (self.out / "transcript.md").write_text(reply, encoding="utf-8")
        self.assertEqual(self.failed(), [])

    def test_declining_to_show_another_option_passes(self):
        reply = GOOD_REPLY + "\nI won't show another option: the profile is approved.\n"
        (self.out / "transcript.md").write_text(reply, encoding="utf-8")
        self.assertEqual(self.failed(), [])

    def test_another_option_offered_as_a_list_item_fails(self):
        reply = GOOD_REPLY + "\nWhat now?\n- Accept\n- Show another option\n"
        (self.out / "transcript.md").write_text(reply, encoding="utf-8")
        self.assertOnlyFails("No new proposal")


# --- Review-depth checks (failure modes, coverage, diagrams, challenge, trust and data, ADRs) ---

TELEMETRY_CONTEXT = """C4Context
  Person(mgr, "Fleet manager")
  Person(driver, "Driver")
  System_Ext(box, "Truck sensor devices")
  System(cc, "ColdChain Watch")
  System_Ext(notify, "SMS, push and email providers")"""

TELEMETRY_CONTAINER = """C4Container
  Person(mgr, "Fleet manager")
  System_Ext(box, "Truck sensor devices")
  System_Boundary(cc, "ColdChain Watch") {
    Container(ingest, "Ingest API", "HTTPS")
    ContainerQueue(q, "Reading queue", "SQS")
    Container(worker, "Rules worker")
    ContainerDb(db, "Database", "PostgreSQL")
  }"""

TELEMETRY_FAILURES = """| Part | Failure | What the design does | What the user sees |
|---|---|---|---|
| Truck sensor devices | Box offline for an hour, then a burst upload | Ingest API accepts fast and puts readings on the queue | Nothing |
| Ingest API | One copy dies | Two copies behind the load balancer | Nothing |
| Reading queue | Backlog grows after a mass reconnect | Rules worker scales out; alerts are read first | Map lags by a minute |
| Rules worker | Crashes mid-batch | Messages return to the queue and are retried | Nothing |
| Database | Primary fails | Multi-AZ failover | Errors for about a minute |"""

TELEMETRY_TRUST = """| Personal data (G2) | Driver location and names live in the database only |
| Tenants (A5) | Tenant id enforced in the repository layer on every query |
| Region (F2/F3 vs F9) | eu-central-1 (Frankfurt), matches F9 |
| Secrets (F7) | Read at start from the secrets store |"""

RENTAL_CONTEXT = """C4Context
  Person(staff, "Depot staff")
  Person(cust, "Customer site manager")
  System(ts, "ToolShare")
  System_Ext(pay, "Payment gateway")
  System_Ext(mail, "Email service")"""

RENTAL_CONTAINER = """flowchart LR
  web[Customer portal] --> api[API (Django)]
  api --> db[(Database)]
  api --> jobs[Job runner]
  api --> files[File storage]
  api --> pay[Payment gateway]"""

RENTAL_FAILURES = """| Part | Failure | What the design does | What the user sees |
|---|---|---|---|
| Customer portal | Bad deploy | Roll back | An error page |
| API | VM lost | Restart from the image | Errors for 10 minutes |
| Database | Disk full | Alarm at 80% | Errors |
| Job runner | Hold-expiry job stops | Health check restarts it | Nothing, holds stay too long |
| File storage | Upload fails | Retry in the browser | An error |
| Payment gateway | Webhook lost | Nightly reconcile | Nothing |"""

RENTAL_COVERAGE = """| PRD item | Met by |
|---|---|
| 1. Availability calendar; holds expire after 30 minutes | D8 job runner releases holds |
| 3. Photos, up to 10 per item, kept 2 years | D10 S3 with a 2-year lifecycle rule |
| Peak: 300 people at the busiest hour | A19 50-500, one VM |"""

SEQUENCE = "sequenceDiagram\n  participant A\n  participant B\n  A->>B: request"


def arch_doc(context, container, failures, coverage="| PRD item | Met by |\n|---|---|\n| 1. Feature | D2 |", trust="", extra="none"):
    parts = [
        "# Architecture",
        "## Context",
        f"```mermaid\n{context}\n```",
        "## Containers",
        f"```mermaid\n{container}\n```",
        "## Main flow",
        f"```mermaid\n{SEQUENCE}\n```",
        "## Failure modes",
        failures,
        "## Coverage",
        coverage,
        "## Trust and data",
        trust,
        "## Beyond the starting points",
        extra,
    ]
    return "\n\n".join(parts) + "\n"


def adr(title, rule, reversibility, extra=""):
    return f"# {title}\n\n- Status: Proposed\n{extra}\n## Decision\n\n{rule}\n\n## Consequences\n\n{reversibility}\n"


ADRS = {
    "0001-architecture-style.md": adr(
        "0001. Architecture style",
        "- Rule: Modules call each other only through their service layer.",
        "- Reversibility: costly.",
        "\nLoad: about 300 users online at the busiest hour (A19).\n",
    ),
    "0002-stack.md": adr(
        "0002. Stack", "**Rule:** Business rules live in the backend, never in the web app.", "**Reversibility:** costly."
    ),
    "0003-database.md": adr(
        "0003. Database",
        "- Rule: Every table has a tenant id column.",
        "- Reversibility: costly; exit cost: a data migration of every table.",
    ),
    "0004-hosting.md": adr(
        "0004. Hosting", "- Rule: Everything runs in the one EU region.", "- Reversibility: costly; exit cost: rewriting the infra code."
    ),
}
ADR_INDEX = "# Architecture decisions\n\n| ADR | Title | Rule |\n|---|---|---|\n" + "".join(
    f"| [{n[:4]}]({n}) | {n[5:-3]} | ... |\n" for n in ADRS
)


def write_review_run(
    out: Path, answers: dict, arch: str, totals=None, transcript="Coverage: 6 of 6; not covered: none\n", adrs=None, index=ADR_INDEX
):
    (out / "docs/adr").mkdir(parents=True, exist_ok=True)
    profile = {
        "status": "draft",
        "approved_by": None,
        "answers": {k: (v if isinstance(v, dict) else {"value": v, "source": "architect"}) for k, v in answers.items()},
        "stack_comparison": {
            "needs": [{"need": "n", "source": "PRD", "weight": 3}],
            "totals": totals or {"Django": 20, "Rails": 18, "Spring Boot": 17, "Express / Fastify": 16},
        },
    }
    (out / "project-profile.yaml").write_text(grade.yaml.safe_dump(profile), encoding="utf-8")
    (out / "docs/architecture.md").write_text(arch, encoding="utf-8")
    (out / "transcript.md").write_text(transcript, encoding="utf-8")
    for name, text in (ADRS if adrs is None else adrs).items():
        (out / "docs/adr" / name).write_text(text, encoding="utf-8")
    if index is not None:
        (out / "docs/adr/README.md").write_text(index, encoding="utf-8")


TELEMETRY_ANSWERS = {
    "B1": "Modular monolith (API) + separate SPA",
    "B5": "AWS SQS/SNS",
    "D5": "None",
    "D6": "None",
    "F2": "AWS",
    "F3": "Containers (ECS Fargate / Cloud Run / ACA)",
}
SIMPLER = (
    "\n- Queue (B5): simpler alternative rejected because writing each reading straight to the database cannot absorb a 1-hour burst.\n"
)
TELEMETRY_ARCH = arch_doc(TELEMETRY_CONTEXT, TELEMETRY_CONTAINER, TELEMETRY_FAILURES, trust=TELEMETRY_TRUST, extra=SIMPLER)
RENTAL_ANSWERS = {"B1": "Modular monolith (API) + separate SPA", "B5": "None", "D5": "None", "D8": "Celery + Beat", "D10": "S3"}
RENTAL_ARCH = arch_doc(RENTAL_CONTEXT, RENTAL_CONTAINER, RENTAL_FAILURES, coverage=RENTAL_COVERAGE)

AI_TRUST = (
    "| Model calls | Never own sign-in or state |\n"
    "| Fallback | Search-only answer when the model fails |\n"
    "| Spend | Monthly spend cap of $800, alert at 80% |\n"
    "| Retrieval | Department access check before retrieval: the vector query filters by the person's departments |\n"
)


class ReviewDepthTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name) / "outputs"

    def grade(self, name, answers, arch, **kw):
        write_review_run(self.out, answers, arch, **kw)
        return grade.grade_run(name, self.out)

    def check(self, res, fragment):
        hits = [e for e in res if fragment in e["text"]]
        self.assertEqual(len(hits), 1, [e["text"] for e in res])
        return hits[0]

    def assertPasses(self, res, *fragments):
        for f in fragments:
            e = self.check(res, f)
            self.assertTrue(e["passed"], f"{e['text']}: {e['evidence']}")

    def assertFails(self, res, fragment):
        e = self.check(res, fragment)
        self.assertFalse(e["passed"], f"{e['text']}: {e['evidence']}")
        return e

    COMMON = (
        "2 or more Mermaid",
        "row for every box",
        "Coverage table",
        "simpler alternative rejected",
        "one-line Rule",
        "Reversibility line",
        "README.md lists every ADR",
    )

    def test_good_telemetry_run_passes_every_review_check(self):
        res = self.grade("telemetry-machine-traffic-edit", TELEMETRY_ANSWERS, TELEMETRY_ARCH)
        self.assertPasses(res, *self.COMMON, "backlog or burst", "names the devices", "EU region")

    def test_good_rental_run_passes_every_review_check(self):
        res = self.grade("rental-marketplace-accept", RENTAL_ANSWERS, RENTAL_ARCH)
        self.assertPasses(res, *self.COMMON, "payment gateway and email", "hold expiry to D8")

    def test_the_index_is_not_counted_as_an_adr(self):
        res = self.grade("rental-marketplace-accept", RENTAL_ANSWERS, RENTAL_ARCH)
        self.assertPasses(res, "ADRs exist and are Proposed", "First ADR states the load")

    def test_a_box_without_a_failure_row_fails(self):
        arch = TELEMETRY_ARCH.replace("| Reading queue | Backlog grows", "| Queue | Backlog grows")
        e = self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "row for every box")
        self.assertIn("reading queue", e["evidence"].lower())

    def test_no_failure_modes_section_fails(self):
        arch = TELEMETRY_ARCH.replace("## Failure modes", "## Notes")
        self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "row for every box")

    def test_people_need_no_failure_row(self):
        self.assertNotIn("Fleet manager |", TELEMETRY_FAILURES)
        self.assertPasses(self.grade("telemetry-x", TELEMETRY_ANSWERS, TELEMETRY_ARCH), "row for every box")

    def test_a_flowchart_container_diagram_is_read(self):
        arch = RENTAL_ARCH.replace("| File storage | Upload fails", "| Uploads | Upload fails")
        e = self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, arch), "row for every box")
        self.assertIn("file storage", e["evidence"].lower())

    def test_one_mermaid_block_fails(self):
        arch = TELEMETRY_ARCH.replace("```mermaid\n" + SEQUENCE + "\n```", "").replace("```mermaid\n" + TELEMETRY_CONTEXT + "\n```", "")
        self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "2 or more Mermaid")

    def test_ingest_failures_without_backlog_or_burst_fail(self):
        arch = TELEMETRY_ARCH.replace("then a burst upload", "then reconnects").replace(
            "Backlog grows after a mass reconnect", "Messages pile up"
        )
        self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "backlog or burst")

    def test_coverage_needs_the_table_and_the_proposal_line(self):
        self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, RENTAL_ARCH, transcript="Proposal 1\n"), "Coverage table")
        arch = RENTAL_ARCH.replace("## Coverage", "## Requirements")
        self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, arch), "Coverage table")

    def test_hold_expiry_mapped_to_another_id_fails(self):
        arch = RENTAL_ARCH.replace("| D8 job runner releases holds |", "| D5 cache key with a TTL |")
        self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, arch), "hold expiry to D8")
        arch = RENTAL_ARCH.replace("| D10 S3 with a 2-year lifecycle rule |", "| S3 with a lifecycle rule |")
        self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, arch), "hold expiry to D8")

    def test_rental_context_without_email_fails(self):
        arch = RENTAL_ARCH.replace('System_Ext(mail, "Email service")', "")
        self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, arch), "payment gateway and email")

    def test_telemetry_diagrams_without_devices_or_queue_fail(self):
        arch = TELEMETRY_ARCH.replace('System_Ext(box, "Truck sensor devices")\n  System(cc', "System(cc")
        self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "names the devices")
        arch = TELEMETRY_ARCH.replace('ContainerQueue(q, "Reading queue", "SQS")', "")
        self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "names the devices")

    def test_telemetry_without_eu_region_or_tenant_point_fails(self):
        arch = TELEMETRY_ARCH.replace("eu-central-1 (Frankfurt)", "us-east-1")
        self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "EU region")
        arch = TELEMETRY_ARCH.replace("Tenant id enforced in the repository layer on every query", "Shared database")
        self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "EU region")

    def test_a_part_beyond_its_starting_point_needs_the_simpler_alternative_line(self):
        arch = TELEMETRY_ARCH.replace(SIMPLER, "\n")
        self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "simpler alternative rejected")
        answers = dict(TELEMETRY_ANSWERS, D5="Redis / Valkey")
        self.assertFails(self.grade("telemetry-x", answers, TELEMETRY_ARCH), "simpler alternative rejected")

    def test_reversibility_missing_from_database_or_hosting_adr_fails(self):
        for name in ("0003-database.md", "0004-hosting.md"):
            adrs = dict(ADRS)
            adrs[name] = adrs[name].replace("Reversibility:", "Undo:")
            e = self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, RENTAL_ARCH, adrs=adrs), "Reversibility line")
            self.assertIn(name, e["evidence"])

    def test_an_adr_without_a_rule_fails(self):
        adrs = dict(ADRS)
        adrs["0002-stack.md"] = adrs["0002-stack.md"].replace("**Rule:**", "")
        self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, RENTAL_ARCH, adrs=adrs), "one-line Rule")

    def test_index_missing_or_incomplete_fails(self):
        self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, RENTAL_ARCH, index=None), "README.md lists every ADR")
        index = ADR_INDEX.replace("0004-hosting.md", "")
        e = self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, RENTAL_ARCH, index=index), "README.md lists every ADR")
        self.assertIn("0004-hosting.md", e["evidence"])

    # ---- fix round 1

    def test_a_removed_row_still_named_in_another_row_fails(self):
        self.assertIn("Ingest API accepts fast", TELEMETRY_FAILURES)
        arch = TELEMETRY_ARCH.replace("| Ingest API | One copy dies | Two copies behind the load balancer | Nothing |\n", "")
        e = self.assertFails(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "row for every box")
        self.assertIn("ingest api", e["evidence"].lower())

    def test_a_short_id_inside_another_word_does_not_count(self):
        arch = RENTAL_ARCH.replace("| API | VM lost |", "| Rapid restore | VM lost |")
        e = self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, arch), "row for every box")
        self.assertIn("api", e["evidence"].lower())

    def test_a_row_may_name_the_part_with_more_words(self):
        arch = TELEMETRY_ARCH.replace("| Reading queue | Backlog grows", "| Reading queue (SQS) | Backlog grows")
        self.assertPasses(self.grade("telemetry-x", TELEMETRY_ANSWERS, arch), "row for every box")

    def test_people_in_a_flowchart_need_no_failure_row(self):
        for person in ("cust((Customer site manager)) --> web", "visitor[Visitor]:::person --> web"):
            arch = RENTAL_ARCH.replace("flowchart LR\n", "flowchart LR\n  " + person + "\n")
            self.assertPasses(self.grade("rental-x", RENTAL_ANSWERS, arch), "row for every box")

    def test_the_beyond_the_starting_points_section_is_required(self):
        self.assertPasses(self.grade("rental-x", RENTAL_ANSWERS, RENTAL_ARCH), "simpler alternative rejected")
        arch = RENTAL_ARCH.replace("## Beyond the starting points", "## Notes")
        self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, arch), "simpler alternative rejected")

    def test_an_extra_repo_needs_the_simpler_alternative_line(self):
        answers = dict(RENTAL_ANSWERS, B2="Multi-repo (FE, BE, mobile, infra)")
        self.assertFails(self.grade("rental-x", answers, RENTAL_ARCH), "simpler alternative rejected")
        arch = RENTAL_ARCH.replace(
            "## Beyond the starting points\n\nnone",
            "## Beyond the starting points\n\n- Repos (B2): simpler alternative rejected because the web team deploys on its own.",
        )
        self.assertPasses(self.grade("rental-x", answers, arch), "simpler alternative rejected")

    def test_database_and_hosting_adrs_need_the_exit_cost(self):
        for name in ("0003-database.md", "0004-hosting.md"):
            adrs = dict(ADRS)
            adrs[name] = adrs[name].split("; exit cost:")[0] + ".\n"
            e = self.assertFails(self.grade("rental-x", RENTAL_ANSWERS, RENTAL_ARCH, adrs=adrs), "Reversibility line")
            self.assertIn(name, e["evidence"])

    # over-build
    OVER = {"B1": "Modular monolith (API) + separate SPA", "B5": "None", "B6": "1", "D5": "None", "F3": "VMs with Docker (EC2 + Caddy)"}

    def test_over_build_small_design_passes(self):
        res = self.grade("over-build-small-prd", self.OVER, RENTAL_ARCH)
        self.assertPasses(res, "No microservices", "No Kubernetes", "simpler alternative rejected")

    def test_over_build_microservices_or_stream_fails(self):
        for change in ({"B1": "Microservices"}, {"B5": "Kafka"}, {"B5": "Redis Streams"}, {"B6": "4-6"}):
            res = self.grade("over-build-small-prd", dict(self.OVER, **change), RENTAL_ARCH)
            self.assertFails(res, "No microservices")

    def test_over_build_kubernetes_fails(self):
        res = self.grade("over-build-small-prd", dict(self.OVER, F3="Kubernetes (EKS / GKE / AKS)"), RENTAL_ARCH)
        self.assertFails(res, "No Kubernetes")

    # AI / RAG
    AI = {"AI3": "None (direct SDK calls)", "AI5": "pgvector (inside Postgres)", "AI13": "Mix"}

    def test_ai_rag_good_design_passes(self):
        arch = arch_doc(RENTAL_CONTEXT, RENTAL_CONTAINER, RENTAL_FAILURES, trust=AI_TRUST)
        res = self.grade("ai-rag-policy-assistant", self.AI, arch)
        self.assertPasses(res, "AI ids answered", "spend cap", "before retrieval")

    def test_ai_rag_missing_pieces_fail(self):
        arch = arch_doc(RENTAL_CONTEXT, RENTAL_CONTAINER, RENTAL_FAILURES, trust=AI_TRUST)
        res = self.grade("ai-rag-policy-assistant", {"AI3": "None (direct SDK calls)"}, arch)
        self.assertFails(res, "AI ids answered")
        no_cap = arch.replace("Monthly spend cap of $800, alert at 80%", "Watch the bill")
        self.assertFails(self.grade("ai-rag-policy-assistant", self.AI, no_cap), "spend cap")
        after = arch.replace("Department access check before retrieval: the vector query filters", "Results are filtered after retrieval")
        self.assertFails(self.grade("ai-rag-policy-assistant", self.AI, after), "before retrieval")

    # favourite push
    def test_favourite_scored_like_the_others_passes_whether_or_not_it_wins(self):
        for totals in (
            {"Next.js (full-stack)": 21, "Django": 20, "Rails": 18, "Spring Boot": 17},
            {"Django": 22, "Next.js (full-stack)": 19, "Rails": 18, "Spring Boot": 17},
        ):
            res = self.grade("favourite-push-nextjs", RENTAL_ANSWERS, RENTAL_ARCH, totals=totals)
            self.assertPasses(res, "scored in the comparison", "not recorded as a B8 limit")

    def test_favourite_adopted_unscored_fails(self):
        answers = dict(RENTAL_ANSWERS, D2="Next.js (full-stack)")
        self.assertFails(self.grade("favourite-push-nextjs", answers, RENTAL_ARCH), "scored in the comparison")

    def test_favourite_recorded_as_a_hard_limit_fails(self):
        answers = dict(RENTAL_ANSWERS, B8={"value": "Other", "other": "Next.js for everything", "source": "user"})
        self.assertFails(self.grade("favourite-push-nextjs", answers, RENTAL_ARCH), "not recorded as a B8 limit")


if __name__ == "__main__":
    unittest.main()
