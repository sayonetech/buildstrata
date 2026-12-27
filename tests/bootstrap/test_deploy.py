"""The deploy, rollback, release and Claude review workflows (ADR 0026, deploy.py).

Each case renders the shipped templates for the fixture profile with some answers changed, parses every workflow as
YAML, and checks its triggers, permissions, environments, pinned actions and the guard that keeps a new repo's CI
green before any cloud setting exists. actionlint checks the rendered workflows when it is on PATH.
"""

import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "bootstrap" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(SCRIPTS))

import deploy  # noqa: E402
import generate  # noqa: E402
import packs  # noqa: E402

# The pins of docs/research/2026-12-27-deploy-and-review.md, and checkout as ci.yml.tmpl has it.
PINS = {
    "actions/checkout": "3d3c42e5aac5ba805825da76410c181273ba90b1",
    "aws-actions/configure-aws-credentials": "789683517d297d8e6dae7a179e3ab5483a61a739",
    "aws-actions/amazon-ecr-login": "4e2d8e39d7a39068ab482ed3757ebcfbe06f5e47",
    "aws-actions/amazon-ecs-render-task-definition": "312c0ac6c469114106a46ec75c89d84f232c0ddc",
    "aws-actions/amazon-ecs-deploy-task-definition": "9063232df05ea8445e5f7a43715a5e9b8a5cfa9f",
    "aws-actions/amazon-ecs-deploy-express-service": "fac9328e4cb23fdf572526b66626700cae2dfa39",
    "docker/setup-buildx-action": "f87e5991a6d7451dcb8d9637bfbc97413f497069",
    "docker/login-action": "8aa5831fb8d48d8f76594c7ddde61ae58019f550",
    "docker/build-push-action": "c3c9e263c25d99ce0380d002d59b67737d91b0dc",
    "google-github-actions/auth": "9f7340860df7cdfaba9f643d21e26ff0024a5e77",
    "google-github-actions/deploy-cloudrun": "2028e2d7d30a78c6910e0632e48dd561b064884d",
    "azure/login": "dd104cccd42cbd608de2c6d3d0c5822097a29b4e",
    "anthropics/claude-code-action": "bbf0250c9672175517039bce8e01e0ec1dfc7b23",
    "googleapis/release-please-action": "27f1e904f8f8f51ba798e71484ab92895a74d0dc",
}
USES = re.compile(r"^\s*-?\s*uses:\s*(\S+?)@([0-9a-f]{40}) # v\d", re.MULTILINE)
F2S = ("AWS", "GCP", "Azure")
F3S = (
    "Containers (ECS Fargate / Cloud Run / ACA)",
    "VMs with Docker (EC2 + Caddy)",
    "Kubernetes (EKS / GKE / AKS)",
    "Serverless functions",
    "PaaS (App Runner / App Service)",
)
N4S = (
    "Merge to main deploys staging; release tag deploys prod",
    "Merge to main deploys prod",
    "Manual deploy from the pipeline",
)
N3S = (
    "Both: Superpowers review before ready-for-review + Claude review on every PR",
    "Claude code review on every PR (GitHub Action)",
    "Superpowers review only",
    "None",
)
EXPECTED_TARGET = {
    ("AWS", "Containers"): "ecs",
    ("AWS", "VMs"): "ec2",
    ("AWS", "PaaS"): "express",
    ("GCP", "Containers"): "cloudrun",
    ("GCP", "PaaS"): "cloudrun",
    ("Azure", "Containers"): "aca",
}
DEPLOY_FILES = {
    ".github/workflows/deploy.yml",
    ".github/workflows/rollback.yml",
    "scripts/deploy/smoke.sh",
}
CLOUD_JOBS = ("build", "migrate", "deploy", "rollback")


def load_some_packs() -> dict:
    """Real packs, loaded one by one: a pack another change is half-way through must not fail these tests."""
    tmp = Path(tempfile.mkdtemp())
    for pack_id in ("fastapi", "django", "rails", "nextjs", "go"):
        if (ROOT / "stack-packs" / pack_id / "pack.yaml").is_file():
            os.symlink(ROOT / "stack-packs" / pack_id, tmp / pack_id)
    try:
        return packs.load_packs(tmp)
    finally:
        shutil.rmtree(tmp)


PACKS = load_some_packs()
BACKEND = {"name": "slotwise-api", "kind": "backend", "stack": "FastAPI", "path": "slotwise-api"}
WEB = {"name": "slotwise-web", "kind": "web", "stack": "Next.js (React)", "path": "slotwise-web"}
APPS = {"name": "slotwise", "kind": "apps", "stack": "FastAPI + Next.js (React)", "path": "slotwise"}
MOBILE = {"name": "slotwise-mobile", "kind": "mobile", "stack": "Flutter", "path": "slotwise-mobile"}


def profile(**answers) -> dict:
    """The fixture profile with answers replaced; None removes one."""
    data = yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())
    for qid, value in answers.items():
        if value is None:
            data["answers"].pop(qid, None)
        else:
            data["answers"][qid] = {"value": value, "source": "user"}
    return data


def render(repo=BACKEND, **answers) -> dict[str, str]:
    files, _ = generate.plan_repo(repo, profile(**answers), ROOT / "templates", "", packs=PACKS)
    return {rel: content for rel, (content, _) in files.items()}


def workflows(files: dict) -> dict[str, dict]:
    return {
        rel.rsplit("/", 1)[1]: yaml.safe_load(text)
        for rel, text in files.items()
        if rel.startswith(".github/workflows/") and rel.endswith(".yml")
    }


def triggers(wf: dict) -> dict:
    on = wf.get("on", wf.get(True))  # PyYAML reads a bare `on` key as True
    return on if isinstance(on, dict) else {on: None}


def steps(job: dict) -> list[dict]:
    return job.get("steps") or []


class DeployValuesTest(unittest.TestCase):
    """deploy.py on its own."""

    def values(self, repo=BACKEND, **answers):
        served = generate.packs_of(repo, profile(**answers), PACKS)
        from questionnaire import confirmed_answers

        return deploy.deploy_values(repo, served, confirmed_answers(profile(**answers)))

    def test_target_for_each_cloud_and_compute(self):
        for f2, f3 in itertools.product(F2S, F3S):
            with self.subTest(f2=f2, f3=f3):
                want = EXPECTED_TARGET.get((f2, f3.split()[0]), "todo")
                values = self.values(F2=f2, F3=f3)
                self.assertEqual(values["pack.deploy_target"], want)
                self.assertEqual(values["pack.deploy_cloud"], f2.lower())

    def test_no_deploy_workflow_for_other_clouds_or_without_a_dockerfile(self):
        for answers in (
            {"F2": "Vercel / Netlify + managed DB"},
            {"F2": "DigitalOcean"},
            {"F2": "On-prem"},
            {"F11": "No Docker"},
        ):
            with self.subTest(**answers):
                values = self.values(**answers)
                self.assertEqual(values["pack.deploy"], "yes")
                self.assertNotIn("pack.deploy_target", values)
                self.assertTrue(values["pack.deploy_todo"])

    def test_only_app_repos_with_github_actions(self):
        self.assertEqual(self.values(MOBILE), {})
        self.assertEqual(self.values(N1="GitLab CI"), {})
        self.assertEqual(self.values(dict(BACKEND, stack="Laravel")), {})  # no pack

    def test_migration_in_the_release_image(self):
        values = self.values()
        self.assertEqual(json.loads(values["pack.deploy_migrate_json"]), ["/app/.venv/bin/alembic", "upgrade", "head"])
        self.assertEqual(values["pack.deploy_backup"], "rds")
        self.assertNotIn("pack.deploy_backup", self.values(D3="MongoDB"))
        self.assertNotIn("pack.deploy_migrate_app", self.values(D3=None))
        self.assertEqual(self.values(F2="GCP").get("pack.deploy_migrate_todo"), "yes")
        self.assertNotIn("pack.deploy_migrate_app", self.values(WEB))

    def test_every_pack_with_a_migrate_command_has_a_release_image_command(self):
        """data/deploy.yaml must keep up with the packs, or their deploys get a "set this up" migration."""
        data = deploy.load()
        for pack_yaml in sorted((ROOT / "stack-packs").glob("*/pack.yaml")):
            pack = yaml.safe_load(pack_yaml.read_text()) or {}
            if (pack.get("commands") or {}).get("migrate"):
                with self.subTest(pack=pack_yaml.parent.name):
                    self.assertIn(pack_yaml.parent.name, data["migrate"])

    def test_apps_repo_matrix(self):
        matrix = json.loads(self.values(APPS)["pack.deploy_matrix"])
        self.assertEqual(
            [(m["app"], m["context"], m["url_var"]) for m in matrix],
            [("backend", "apps/backend", "APP_URL"), ("web", "apps/web", "WEB_URL")],
        )
        self.assertEqual(matrix[0]["smoke_path"], "/readyz")


class WorkflowShapeTest(unittest.TestCase):
    """Every F2 x F3 x N4 x N3 case: parses, pins, permissions, triggers, environments and the guard."""

    def check_common(self, files: dict, label: str):
        for rel, text in files.items():
            if not rel.startswith(".github/workflows/"):
                continue
            wf = yaml.safe_load(text)
            self.assertIsInstance(wf, dict, f"{label} {rel}")
            self.assertEqual(wf.get("permissions"), {"contents": "read"}, f"{label} {rel}: top-level permissions")
            for line in text.splitlines():
                if re.match(r"^\s*-?\s*uses:\s*[\w-]+/", line):
                    m = USES.match(line)
                    self.assertTrue(m, f"{label} {rel}: not pinned to a full SHA with a version comment: {line.strip()}")
                    action = "/".join(m.group(1).split("/")[:2])
                    if action in PINS:
                        self.assertEqual(m.group(2), PINS[action], f"{label} {rel}: {action}")
            for name, job in wf["jobs"].items():
                for step in steps(job):
                    self.assertNotIn("${{", step.get("run", ""), f"{label} {rel} {name}: expressions go through env")
                    if "actions/checkout@" in str(step.get("uses", "")):
                        self.assertIs(step["with"]["persist-credentials"], False, f"{label} {rel} {name}")

    def check_deploy(self, files: dict, label: str, f2: str, f3: str):
        wf = workflows(files)
        deploy_wf, rollback_wf = wf["deploy.yml"], wf["rollback.yml"]
        on = triggers(deploy_wf)
        self.assertEqual(set(on), {"workflow_call", "workflow_dispatch"}, label)
        self.assertTrue(on["workflow_call"]["inputs"]["environment"]["required"], label)
        self.assertEqual(on["workflow_dispatch"]["inputs"]["environment"]["options"], ["staging", "production"])
        self.assertEqual(deploy_wf["concurrency"], {"group": "deploy-${{ inputs.environment }}", "cancel-in-progress": False})
        self.assertEqual(rollback_wf["concurrency"], deploy_wf["concurrency"], label)
        jobs = deploy_wf["jobs"]
        # the guard: config reads a repository variable and says whether to go on; every cloud job waits for it
        self.assertNotIn("environment", jobs["config"], label)
        self.assertNotIn("permissions", jobs["config"], label)
        check = next(s for s in steps(jobs["config"]) if s.get("id") == "check")
        self.assertRegex(check["env"]["SETTING"], r"^\$\{\{ vars\.[A-Z_]+ \}\}$", label)
        self.assertIn('echo "ready=false"', check["run"])
        for name in CLOUD_JOBS:
            if name not in jobs:
                continue
            job = jobs[name]
            self.assertEqual(job["if"], "needs.config.outputs.ready == 'true'", f"{label} {name}")
            self.assertIn("config", [job["needs"]] if isinstance(job["needs"], str) else job["needs"], f"{label} {name}")
            self.assertEqual(job["permissions"], {"contents": "read", "id-token": "write"}, f"{label} {name}")
            self.assertTrue(job["environment"].startswith("${{ inputs.environment }}"), f"{label} {name}")
        self.assertEqual(jobs["deploy"]["needs"], ["config", "build", "migrate"], label)
        text = files[".github/workflows/deploy.yml"]
        target = EXPECTED_TARGET.get((f2, f3.split()[0]), "todo")
        if target == "todo":
            self.assertIn("set this up: the image is built and pushed", text, label)
            self.assertNotIn("Smoke check", text, label)
        else:
            self.assertIn("scripts/deploy/smoke.sh", text, label)
            self.assertNotIn("set this up: the image", text, label)
        if f2 == "AWS" and target in ("ecs", "ec2", "express"):
            self.assertIn("aws rds create-db-snapshot", text, label)
            self.assertIn("scripts/deploy/ec2.sh migrate" if target == "ec2" else "scripts/deploy/ecs-migrate.sh", text)
        else:
            self.assertIn("set this up: back up the PostgreSQL database, then run the backend migration", text, label)
        # rollback: by hand only, an image tag, no migration
        self.assertEqual(set(triggers(rollback_wf)), {"workflow_dispatch"}, label)
        self.assertTrue(triggers(rollback_wf)["workflow_dispatch"]["inputs"]["image_tag"]["required"])
        self.assertNotIn("migrate", rollback_wf["jobs"])
        for step in steps(rollback_wf["jobs"]["rollback"]):
            self.assertNotIn("migrat", step.get("run", ""), label)
            self.assertNotIn("migrat", str(step.get("env", "")), label)

    def check_callers(self, files: dict, label: str, n4: str):
        wf = workflows(files)
        if n4.startswith("Merge to main deploys staging"):
            main = wf["deploy-main.yml"]
            self.assertEqual(triggers(main)["workflow_run"], {"workflows": ["CI"], "types": ["completed"], "branches": ["main"]})
            job = main["jobs"]["deploy"]
            self.assertEqual(job["with"]["environment"], "staging", label)
            self.assertIn("workflow_run.conclusion == 'success'", job["if"])
            self.assertIn("workflow_run.event == 'push'", job["if"])
            release = wf["release.yml"]  # the fixture's N7 is release-please
            self.assertEqual(triggers(release), {"push": {"branches": ["main"]}})
            prod = release["jobs"]["deploy-production"]
            self.assertEqual(prod["if"], "needs.release.outputs.release_created == 'true'", label)
            self.assertEqual(prod["with"], {"environment": "production", "ref": "${{ needs.release.outputs.tag_name }}"})
            self.assertNotIn("deploy-production.yml", wf, label)
        elif n4.startswith("Merge to main deploys prod"):
            self.assertEqual(wf["deploy-main.yml"]["jobs"]["deploy"]["with"]["environment"], "production", label)
            self.assertNotIn("deploy-production", wf["release.yml"]["jobs"], label)
        else:
            self.assertNotIn("deploy-main.yml", wf, label)
            self.assertNotIn("deploy-production.yml", wf, label)
            self.assertNotIn("deploy-production", wf["release.yml"]["jobs"], label)
        for name, w in wf.items():
            for job in w["jobs"].values():
                if job.get("uses") == "./.github/workflows/deploy.yml":
                    self.assertEqual(job["permissions"], {"contents": "read", "id-token": "write"}, f"{label} {name}")

    def test_every_case(self):
        for f2, f3, n4, n3 in itertools.product(F2S, F3S, N4S, N3S):
            label = f"{f2} | {f3} | {n4} | {n3}"
            with self.subTest(case=label):
                files = render(F2=f2, F3=f3, N4=n4, N3=n3)
                todo = EXPECTED_TARGET.get((f2, f3.split()[0]), "todo") == "todo"
                self.assertTrue({".github/workflows/deploy.yml", ".github/workflows/rollback.yml"} <= set(files), label)
                self.assertEqual("scripts/deploy/smoke.sh" in files, not todo, label)
                self.check_common(files, label)
                self.check_deploy(files, label, f2, f3)
                self.check_callers(files, label, n4)
                has_review = ".github/workflows/claude-review.yml" in files
                self.assertEqual(has_review, "Claude" in n3, label)

    def test_other_clouds_get_a_todo_and_no_workflow(self):
        for f2 in ("Vercel / Netlify + managed DB", "DigitalOcean", "On-prem"):
            with self.subTest(f2=f2):
                files = render(F2=f2)
                for rel in DEPLOY_FILES | {".github/workflows/deploy-main.yml", "scripts/deploy/ecs-migrate.sh"}:
                    self.assertNotIn(rel, files)
                self.assertIn("- TODO: no deploy workflow is generated for", files["docs/deploy.md"])
                self.assertIn("- TODO: no deploy workflow is generated for", files["README.md"])
                self.assertNotIn("deploy-production", workflows(files)["release.yml"]["jobs"])

    def test_tag_deploys_when_release_please_does_not_tag(self):
        for n7 in ("Date-based tags", "None"):
            with self.subTest(n7=n7):
                wf = workflows(render(N7=n7))
                self.assertNotIn("release.yml", wf)
                prod = wf["deploy-production.yml"]
                self.assertEqual(triggers(prod), {"push": {"tags": ["v*"]}})
                self.assertEqual(prod["jobs"]["deploy"]["with"]["environment"], "production")

    def test_manual_migration_approval(self):
        jobs = workflows(render(N6="Manual approval step"))["deploy.yml"]["jobs"]
        self.assertEqual(jobs["migrate"]["environment"], "${{ inputs.environment }}-migrations")
        self.assertEqual(jobs["deploy"]["environment"], "${{ inputs.environment }}")

    def test_no_database_no_migration_job(self):
        jobs = workflows(render(D3=None))["deploy.yml"]["jobs"]
        self.assertNotIn("migrate", jobs)
        self.assertEqual(jobs["deploy"]["needs"], ["config", "build"])

    def test_web_repo_and_apps_repo(self):
        web = render(WEB)
        jobs = workflows(web)["deploy.yml"]["jobs"]
        self.assertNotIn("migrate", jobs)
        self.assertEqual([m["smoke_path"] for m in jobs["deploy"]["strategy"]["matrix"]["include"]], [PACKS["nextjs"]["health"]["path"]])
        apps = render(APPS)
        jobs = workflows(apps)["deploy.yml"]["jobs"]
        self.assertEqual([m["app"] for m in jobs["build"]["strategy"]["matrix"]["include"]], ["backend", "web"])
        self.assertIn("| `WEB_URL` |", apps["docs/deploy.md"])
        self.assertNotIn("| `WEB_URL` |", render()["docs/deploy.md"])

    def test_environments_follow_f4(self):
        wf = workflows(render(F4="dev + QA + staging + prod"))
        options = triggers(wf["deploy.yml"])["workflow_dispatch"]["inputs"]["environment"]["options"]
        self.assertEqual(options, ["qa", "staging", "production"])
        files = render(F4="dev + prod")
        self.assertNotIn(".github/workflows/deploy-main.yml", files)  # no staging to deploy main to
        self.assertEqual(
            triggers(workflows(files)["rollback.yml"])["workflow_dispatch"]["inputs"]["environment"]["options"], ["production"]
        )

    def test_repos_that_deploy_nothing(self):
        for repo in (MOBILE,):
            with self.subTest(repo=repo["kind"]):
                files = render(repo)
                for rel in DEPLOY_FILES | {"docs/deploy.md", "docs/runbooks/deploy.md", ".github/workflows/release.yml"}:
                    self.assertNotIn(rel, files)
                self.assertIn(".github/workflows/claude-review.yml", files)  # N3 asks for it on every PR
        self.assertFalse([rel for rel in render(N1="GitLab CI") if rel.startswith(".github/workflows/")])


class ClaudeReviewTest(unittest.TestCase):
    def test_review_workflow(self):
        files = render()
        wf = workflows(files)["claude-review.yml"]
        self.assertEqual(set(triggers(wf)), {"pull_request"})
        self.assertNotIn("pull_request_target", files[".github/workflows/claude-review.yml"])
        self.assertEqual(triggers(wf)["pull_request"]["types"], ["opened", "synchronize", "ready_for_review", "reopened"])
        job = wf["jobs"]["review"]
        self.assertIn("github.event.pull_request.draft == false", job["if"])
        self.assertIn("head.repo.full_name == github.repository", job["if"])
        self.assertEqual(job["permissions"], {"contents": "read", "pull-requests": "write", "id-token": "write"})
        guard, checkout, prepare, action, post = steps(job)
        self.assertEqual(guard["id"], "key")
        self.assertEqual(guard["env"]["ANTHROPIC_API_KEY"], "${{ secrets.ANTHROPIC_API_KEY }}")
        for step in (checkout, prepare, action):
            self.assertEqual(step["if"], "steps.key.outputs.ready == 'true'")
        # the diff is prepared before the review, which gets no shell, no web and no reads outside the checkout
        self.assertIn("git diff", prepare["run"])
        args = action["with"]["claude_args"]
        self.assertIn('--disallowedTools "Bash,', args)
        self.assertNotIn("gh pr comment", args)
        self.assertIn("Read(./**)", args)
        # a separate step posts the summary, holding no Claude secret, and refuses one shaped like a token
        self.assertIn("gh pr comment", post["run"])
        self.assertIn("sk-ant-", post["run"])
        self.assertNotIn("ANTHROPIC_API_KEY", str(post.get("env", {})))
        self.assertTrue(action["uses"].startswith("anthropics/claude-code-action@" + PINS["anthropics/claude-code-action"]))
        self.assertIn("--max-turns 15", action["with"]["claude_args"])
        self.assertIn("--allowedTools", action["with"]["claude_args"])
        self.assertNotIn("allow_fork_prs", action["with"])
        self.assertIn("CLAUDE_CODE_OAUTH_TOKEN", action["with"]["claude_code_oauth_token"])

    def test_readme_says_how_to_turn_it_on(self):
        self.assertIn("## Pull request review", render()["README.md"])
        self.assertNotIn("## Pull request review", render(N3="None")["README.md"])


class DocsTest(unittest.TestCase):
    def test_runbooks_and_first_deploy_checklist(self):
        files = render()
        for rel in ("docs/runbooks/deploy.md", "docs/runbooks/rollback.md"):
            for heading in ("| Purpose and outcome |", "| Tools |", "| Permissions |", "| Owner |", "| Escalation |", "## Steps"):
                self.assertIn(heading, files[rel], rel)
        checklist = files["docs/deploy.md"]
        for item in (
            "**Cloud account**",
            "**Infra state**",
            "**Deploy identity",
            "**GitHub environments**",
            "**Variables**",
            "**Domain and TLS**",
        ):
            self.assertIn(item, checklist)
        self.assertIn("repo:<owner>@<owner id>/<repo>@<repo id>:environment:<environment>", checklist)
        self.assertIn("gh workflow run rollback.yml", files["docs/runbooks/rollback.md"])
        self.assertIn("never runs a down-migration", files["CLAUDE.md"])
        self.assertNotIn("docs/runbooks/deploy.md", render(K1=["CHANGELOG"], K6=None))

    def test_scripts_parse(self):
        bash = shutil.which("bash")
        if not bash:
            self.skipTest("bash is not installed")
        for answers in ({}, {"F3": "VMs with Docker (EC2 + Caddy)"}, {"F3": "PaaS (App Runner / App Service)"}):
            files = render(**answers)
            for rel, text in files.items():
                if rel.startswith("scripts/deploy/"):
                    with self.subTest(rel=rel, **answers):
                        self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))
                        subprocess.run([bash, "-n"], input=text, text=True, check=True)


@unittest.skipUnless(shutil.which("actionlint"), "actionlint is not installed")
class ActionlintTest(unittest.TestCase):
    """actionlint (with shellcheck when it is installed) on the workflows of each distinct case."""

    def test_rendered_workflows(self):
        cases = [dict(F2=f2, F3=f3, N4=n4) for f2, f3, n4 in itertools.product(F2S, F3S, N4S)]
        cases += [dict(N7="None"), dict(N6="Manual approval step"), dict(D3=None)]
        for repo, answers in [(BACKEND, c) for c in cases] + [(APPS, {}), (WEB, {}), (APPS, {"F3": F3S[1]})]:
            with self.subTest(repo=repo["kind"], **answers), tempfile.TemporaryDirectory() as tmp:
                for rel, text in render(repo, **answers).items():
                    if rel.startswith(".github/workflows/"):
                        path = Path(tmp) / rel
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(text)
                subprocess.run(["git", "init", "-q", tmp], check=True)  # actionlint looks for the repo root
                result = subprocess.run(["actionlint", "-no-color"], cwd=tmp, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
