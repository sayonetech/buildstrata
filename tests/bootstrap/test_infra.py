"""The Terraform / OpenTofu starter (ADR 0025, skills/bootstrap/scripts/infra.py).

Each case renders the shipped templates under templates/infra/ for the fixture profile with some answers changed, and
checks where the starter lands, which files it has, the names the deploy workflows look for, the Makefile targets,
the tools it pins and the security rules of the CI identities. With INFRA_VALIDATE=1 and terraform on PATH, every
render is also checked with `terraform fmt -check` and `init -backend=false` + `validate` (it downloads providers).
"""

import copy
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
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import infra  # noqa: E402
import repo_tools  # noqa: E402

TEMPLATES = ROOT / "templates"
DATA = infra.load()
BASE = yaml.safe_load((ROOT / "examples" / "clinic" / "project-profile.yaml").read_text(encoding="utf-8"))
F3 = {
    "ecs": "Containers (ECS Fargate / Cloud Run / ACA)",
    "ec2": "VMs with Docker (EC2 + Caddy)",
    "eks": "Kubernetes (EKS / GKE / AKS)",
    "lambda": "Serverless functions",
    "paas": "PaaS (App Runner / App Service)",
}
APPS = {"backend": {"port": 8000, "health_path": "/healthz"}, "web": {"port": 3000, "health_path": "/healthz"}}


def profile(monorepo=False, **answers):
    p = copy.deepcopy(BASE)
    p["project"] = {"name": "SlotWise", "slug": "slotwise"}
    a = p["answers"]
    base = {"F1": "Terraform", "F2": "AWS", "F3": F3["ecs"], "N1": "GitHub Actions"}
    for k, v in {**base, **answers}.items():
        if v is None:
            a.pop(k, None)
        else:
            a[k] = {"value": v, "source": "user", "confirmed": True}
    for q in a.values():
        if isinstance(q, dict):
            q.setdefault("confirmed", True)
    slug = "slotwise"
    infra_repo = {"name": f"{slug}-infra", "kind": "infra"}
    apps_repo = {"name": slug if monorepo else f"{slug}-api", "kind": "apps"}
    p["repos"] = [apps_repo] if monorepo else [apps_repo, infra_repo]
    return p, (apps_repo if monorepo else infra_repo)


def render(monorepo=False, apps=APPS, **answers):
    p, repo = profile(monorepo, **answers)
    return infra.plan(repo, p, TEMPLATES, apps=apps)


class WhereTest(unittest.TestCase):
    def test_infra_repo_gets_it_at_its_root(self):
        files, shared, tools = render()
        self.assertIn("main.tf", files)
        self.assertIn("bootstrap/main.tf", files)
        self.assertIn(infra.WORKFLOW, files)
        self.assertEqual(tools.get("pack.tf_infra_repo"), "yes")
        self.assertIn("plan", shared["pack.infra_phony"].split())
        self.assertTrue(shared["pack.infra_setup"].strip())

    def test_monorepo_gets_it_in_infra_with_tf_targets(self):
        files, shared, tools = render(monorepo=True)
        self.assertIn("infra/main.tf", files)
        self.assertIn("infra/README.md", files)
        self.assertNotIn("main.tf", files)
        self.assertNotIn("pack.tf_infra_repo", tools)
        self.assertTrue(all(t.startswith("tf-") for t in shared["pack.infra_phony"].split()))
        self.assertIn("TF_DIR ?= infra", shared["pack.infra_make"])

    def test_the_apps_repo_of_a_split_project_gets_nothing(self):
        p, _ = profile()
        files, shared, tools = infra.plan(p["repos"][0], p, TEMPLATES, apps=APPS)
        self.assertEqual((files, shared, tools), ({}, {}, {}))

    def test_other_engines_and_clouds_get_a_readme_todo(self):
        for answers in ({"F1": "Pulumi"}, {"F2": "DigitalOcean"}):
            with self.subTest(**answers):
                files, shared, _ = render(**answers)
                self.assertEqual(files, {})
                self.assertIn("not generated", shared["pack.infra_todo"])

    def test_no_infrastructure_as_code_gets_nothing(self):
        files, shared, _ = render(F1="Manual (console / scripts)")
        self.assertEqual((files, shared), ({}, {}))


class FilesTest(unittest.TestCase):
    def test_every_render_is_fully_substituted(self):
        cases = [{"F3": v} for v in F3.values()] + [{"F2": "GCP"}, {"F2": "Azure"}, {"F1": "OpenTofu"}]
        for answers in cases:
            for monorepo in (False, True):
                with self.subTest(monorepo=monorepo, **answers):
                    files, _, _ = render(monorepo=monorepo, **answers)
                    for rel, (content, _) in files.items():
                        self.assertNotRegex(
                            content, r"\{\{(?!\s*(github|vars|secrets|matrix|env|steps|needs|inputs|fromJSON|format)\b)", rel
                        )

    def test_aws_compute_follows_f3(self):
        expect = {
            "ecs": "compute-ecs-fargate.tf",
            "ec2": "compute-ec2-caddy.tf",
            "eks": "compute-eks.tf",
            "lambda": "compute-lambda.tf",
            "paas": "compute-ecs-fargate.tf",
        }
        for key, name in expect.items():
            with self.subTest(f3=key):
                files, _, _ = render(F3=F3[key])
                computes = sorted(r for r in files if r.startswith("compute-"))
                self.assertEqual(computes, [name])
                self.assertEqual("templates/ec2-user-data.sh.tftpl" in files, key == "ec2")

    def test_one_tfvars_and_backend_per_environment_named_as_the_deploy_environments(self):
        files, _, _ = render(F4="dev + staging + prod")
        self.assertEqual(
            sorted(r for r in files if r.startswith("env/") and r.endswith(".tfvars")),
            ["env/dev.tfvars", "env/production.tfvars", "env/staging.tfvars"],
        )
        self.assertIn("env/production.s3.tfbackend", files)
        self.assertNotIn("env/prod.tfvars", files)

    def test_lint_scan_and_ignore_files(self):
        files, _, _ = render()
        for name in (".tflint.hcl", ".trivyignore", ".gitignore", "bootstrap/README.md", infra.RUNBOOK):
            self.assertIn(name, files)
        self.assertNotIn(".terraform.lock.hcl", files[".gitignore"][0].split("\n"))

    def test_gcp_and_azure_starters(self):
        gcp, _, _ = render(F2="GCP")
        self.assertIn("compute-cloud-run.tf", gcp)
        self.assertIn('backend "gcs"', gcp["versions.tf"][0])
        azure, _, _ = render(F2="Azure")
        self.assertIn("compute-container-apps.tf", azure)
        self.assertIn('backend "azurerm"', azure["versions.tf"][0])
        self.assertIn("env/dev.azurerm.tfbackend", azure)


class NamesTest(unittest.TestCase):
    """The names the deploy workflows (templates/common/.github/workflows/deploy.yml.tmpl) look for."""

    def test_aws_ecs_service_container_cluster_and_images(self):
        files, _, _ = render()
        ecs = files["compute-ecs-fargate.tf"][0]
        self.assertRegex(ecs, r'\n  name\s+= "\$\{var.project\}-\$\{each.key\}"')  # service <slug>-<app>
        self.assertIn("(each.key) = {", ecs)  # container <app>
        self.assertRegex(ecs, r'module "cluster" \{[^}]*\n  name\s+= local.name')  # cluster <slug>-<env>
        boot = files["bootstrap/main.tf"][0]
        self.assertRegex(boot, r'repository_name\s+= "\$\{var.project\}-\$\{each.key\}"')
        self.assertIn('default     = ["backend", "web"]', files["bootstrap/variables.tf"][0])
        self.assertIn("backend = { port = 8000", files["variables.tf"][0])
        self.assertIn("web     = { port = 3000", files["variables.tf"][0])

    def test_aws_ec2_tags_and_folder(self):
        files, _, _ = render(F3=F3["ec2"])
        self.assertRegex(files["providers.tf"][0], r"App\s+= var.project")
        self.assertRegex(files["providers.tf"][0], r"Environment\s+= var.environment")
        user_data = files["templates/ec2-user-data.sh.tftpl"][0]
        self.assertIn("/opt/${project}", user_data)
        self.assertIn("release.env", user_data)

    def test_production_is_named_production(self):
        files, _, _ = render(F4="dev + staging + prod")
        self.assertIn('var.environment == "production"', files["main.tf"][0])
        self.assertIn("production", files["bootstrap/variables.tf"][0])


class MakeTest(unittest.TestCase):
    def test_targets_have_help_and_destroy_refuses_production(self):
        for monorepo in (False, True):
            _, shared, _ = render(monorepo=monorepo)
            make = shared["pack.infra_make"]
            n = "tf-" if monorepo else ""
            for name in ("init", "plan", "apply", "destroy", "check", "bootstrap", "bootstrap-migrate"):
                self.assertRegex(make, rf"(?m)^{n}{re.escape(name)}:.* ## ", name)
            self.assertIn('"$(ENV)" != "production"', make)

    def test_opentofu_drives_tofu(self):
        files, shared, tools = render(F1="OpenTofu")
        self.assertIn("TF ?= tofu", shared["pack.infra_make"])
        self.assertIn("opentofu/setup-opentofu@", files[infra.WORKFLOW][0])
        self.assertEqual(tools["pack.tf_engine"], "opentofu")


class ToolsTest(unittest.TestCase):
    def test_pins_equal_data_infra_yaml(self):
        tools = repo_tools.load()["tools"]
        self.assertEqual(str(tools["terraform"]["setup"]["pin"]), str(DATA["engines"]["Terraform"]["version"]))
        self.assertEqual(str(tools["opentofu"]["setup"]["pin"]), str(DATA["engines"]["OpenTofu"]["version"]))
        self.assertEqual(str(tools["tflint"]["setup"]["pin"]), str(DATA["tflint"]["version"]))
        self.assertEqual(str(tools["trivy"]["setup"]["pin"]), str(DATA["trivy"]["version"]))

    def test_engine_is_a_setup_tool_in_an_infra_repo_only(self):
        for monorepo, engine, want in ((False, "Terraform", "terraform"), (True, "OpenTofu", "opentofu")):
            with self.subTest(monorepo=monorepo):
                _, _, values = render(monorepo=monorepo, F1=engine)
                tools = {t["id"]: t for t in repo_tools.tools_for([], values)}
                self.assertEqual(tools[want]["for"] == repo_tools.SETUP, not monorepo)
                self.assertIn("tflint", tools)
                self.assertIn("trivy", tools)

    def test_install_and_doctor_list_the_infra_tools_as_generate_does(self):
        # programs.py (install) and doctor.py ask generate.tool_answers, so an infra repo needs its engine there too
        import generate

        p, repo = profile()
        packs = generate.load_stack_packs(ROOT)
        values = generate.tool_answers(repo, p, ROOT, packs)
        ids = {t["id"] for t in repo_tools.tools_for(generate.packs_of(repo, p, packs), values)}
        self.assertLessEqual({"terraform", "tflint", "trivy"}, ids)


class SecurityTest(unittest.TestCase):
    """The six security rules of the CI identities (ADR 0025)."""

    def setUp(self):
        files, _, _ = render(F4="dev + staging + prod")
        self.boot = files["bootstrap/main.tf"][0]
        self.workflow = files[infra.WORKFLOW][0]
        self.root = files["main.tf"][0]

    def test_no_administrator_access(self):
        self.assertNotIn('AdministratorAccess"', self.boot.replace("never AdministratorAccess", ""))
        self.assertIn("permissions_boundary", self.boot)

    def test_boundary_carried_by_every_new_role_and_never_removed(self):
        for sid in ("NewRolesCarryTheBoundary", "NoBoundaryRemoval", "IamOnlyUnderOwnPrefix", "NoUsersOrKeys"):
            self.assertIn(sid, self.boot)
        self.assertIn("iam_permissions_boundary_arn", self.root)

    def test_plan_roles_read_only_their_own_state(self):
        for sid in ("NoOtherObjects", "NoSecretValues", "OnlyPublicParameters"):
            self.assertIn(sid, self.boot)

    def test_other_environments_are_denied_by_tag(self):
        for sid in ("NotOtherEnvironments", "NoTaggingAsOtherEnvironments", "NotOtherEnvironmentsDatabaseSecrets"):
            self.assertIn(sid, self.boot)

    def test_pull_requests_never_plan_production(self):
        self.assertIn('env != "production"', self.boot)
        self.assertIn("plan-production:", self.workflow)
        self.assertIn("environment: production", self.workflow)

    def test_migrations_environment_is_trusted_only_when_listed(self):
        for cloud in ("AWS", "GCP", "Azure"):
            with self.subTest(cloud=cloud):
                files, _, _ = render(F2=cloud)
                boot = files["bootstrap/main.tf"][0]
                self.assertIn("contains(var.migration_approval_environments", boot)
                self.assertIn('variable "migration_approval_environments"', files["bootstrap/variables.tf"][0])

    def test_gcp_state_policy_is_authoritative_and_projects_are_separate(self):
        files, _, _ = render(F2="GCP")
        boot = files["bootstrap/main.tf"][0]
        self.assertIn('resource "google_storage_bucket_iam_policy" "state"', boot)
        self.assertNotIn("google_storage_bucket_iam_member", boot)
        self.assertNotIn('"roles/viewer"', boot)
        self.assertIn("!contains(values(var.environment_projects), var.project_id)", boot)
        self.assertNotIn("lookup(var.environment_projects, env, var.project_id)", boot)

    def test_azure_plan_reads_state_and_production_has_its_own_registry(self):
        files, _, _ = render(F2="Azure", F4="dev + staging + prod")
        boot = files["bootstrap/main.tf"][0]
        self.assertNotIn("Storage Blob Data Contributor", boot)
        self.assertIn("Storage Blob Data Reader", boot)
        self.assertIn('resource "azurerm_container_registry" "production"', boot)
        self.assertIn('each.value.env == "production" ? "AcrPull" : "AcrPush"', boot)
        self.assertIn("TF_CLI_ARGS_plan: -lock=false", files[infra.WORKFLOW][0])

    def test_trust_uses_immutable_ids(self):
        self.assertIn("repo:${var.github_owner}@${var.github_owner_id}/${var.github_repo}@${var.github_repo_id}", self.boot)
        self.assertIn("-migrations", self.boot)


@unittest.skipUnless(os.environ.get("INFRA_VALIDATE") == "1" and shutil.which("terraform"), "set INFRA_VALIDATE=1 with terraform on PATH")
class ValidateTest(unittest.TestCase):
    def test_every_render_formats_and_validates(self):
        cases = [{"F3": v} for v in F3.values()] + [{"F2": "GCP"}, {"F2": "Azure"}]
        env = {**os.environ, "TF_IN_AUTOMATION": "1", "TF_PLUGIN_CACHE_DIR": tempfile.mkdtemp()}
        for answers in cases:
            with self.subTest(**answers), tempfile.TemporaryDirectory() as tmp:
                files, _, _ = render(**answers)
                for rel, (content, _) in files.items():
                    f = Path(tmp) / rel
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(content, encoding="utf-8")
                fmt = subprocess.run(["terraform", "fmt", "-check", "-recursive", tmp], capture_output=True, text=True)
                self.assertEqual(fmt.returncode, 0, fmt.stdout)
                for root in (tmp, f"{tmp}/bootstrap"):
                    for args in (["init", "-backend=false", "-input=false"], ["validate"]):
                        r = subprocess.run(["terraform", f"-chdir={root}", *args], capture_output=True, text=True, env=env)
                        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
