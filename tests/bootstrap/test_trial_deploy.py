"""Deploy-to-AWS and security bugs found by the #123 trial (#132-#140, #142, #151, #155, #160).

#160 (ADR 0048): production deploys and rolls back by the image digest its own build recorded, never by a tag.

Each case renders the shipped templates for the fixture profile with some answers changed and checks the rendered
files. Some run the rendered scripts with fake `aws`, `docker`, `flock` and `sleep` commands on PATH, so nothing reaches
a cloud. With terraform on PATH, the server's boot script is rendered by Terraform's own `templatefile`. With
SEMGREP=1 and uvx on PATH, the generated infra repo is scanned with the command its CI runs (it fetches the rules).
"""

import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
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
import infra  # noqa: E402
import packs  # noqa: E402
from questionnaire import confirmed_answers  # noqa: E402

PACKS = packs.load_packs(ROOT / "stack-packs")
INFRA = infra.load()
BACKEND = {"name": "slotwise-api", "kind": "backend", "stack": "FastAPI", "path": "slotwise-api"}
WEB = {"name": "slotwise-web", "kind": "web", "stack": "Next.js (React)", "path": "slotwise-web"}
INFRA_REPO = {"name": "slotwise-infra", "kind": "infra", "stack": "Terraform", "path": "slotwise-infra"}
F3 = {
    "ecs": "Containers (ECS Fargate / Cloud Run / ACA)",
    "ec2": "VMs with Docker (EC2 + Caddy)",
    "eks": "Kubernetes (EKS / GKE / AKS)",
    "lambda": "Serverless functions",
    "paas": "PaaS (App Runner / App Service)",
}
EC2 = {"F3": F3["ec2"]}
SEMGREP = ["uvx", "semgrep==1.190.0", "scan", "--config", "p/default", "--error", "--metrics", "off"]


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


def backend_packs_without_migrate() -> dict[str, str]:
    """pack id -> a D2 answer it serves, for every backend pack that names no migration command."""
    questions = yaml.safe_load((ROOT / "data" / "questionnaire.yaml").read_text())
    d2 = next(q for section in questions["sections"] for q in section["questions"] if q["id"] == "D2")
    options = {o if isinstance(o, str) else o["text"] for o in d2["options"]}
    out = {}
    for pack_id, pack in PACKS.items():
        served = [m for m in pack.get("matches", []) if m in options]
        if served and not (pack.get("commands") or {}).get("migrate"):
            out[pack_id] = served[0]
    return out


def fakes(folder: Path, **scripts: str) -> dict:
    """An environment whose PATH starts with `folder`, holding one shell script per name."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in scripts.items():
        (folder / name).write_text("#!/bin/bash\n" + body)
        (folder / name).chmod(0o755)
    return {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}


def write_tree(files: dict[str, str], root: Path) -> None:
    for rel, content in files.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8")


def boot_script(user_data_tftpl: str, apps: dict, secrets: dict, image_tag: str = "") -> str:
    """The server's boot script, rendered by Terraform's templatefile as compute-ec2-caddy.tf renders it."""
    with tempfile.TemporaryDirectory() as tmp:
        tpl = Path(tmp) / "user-data.sh.tftpl"
        tpl.write_text(user_data_tftpl)
        args = {
            "project": "slotwise",
            "region": "ap-south-1",
            "registry": "123456789012.dkr.ecr.ap-south-1.amazonaws.com",
            "apps": apps,
            "image_tag": image_tag,
            "caddyfile": ":80 {\n  respond 200\n}\n",
            "caddy": "caddy:2",
            "compose": "2.29.7",
            "secrets": secrets,
        }
        expr = f"templatefile({json.dumps(str(tpl))}, jsondecode({json.dumps(json.dumps(args))}))"
        r = subprocess.run(["terraform", f"-chdir={tmp}", "console"], input=expr, capture_output=True, text=True, timeout=120)
        if r.returncode:
            raise AssertionError(r.stderr)
        out = r.stdout.strip()
        # console prints a multi-line string as a heredoc: <<EOT ... EOT
        m = re.fullmatch(r"<<EOT\n(.*)\nEOT", out, re.DOTALL)
        return m.group(1) + "\n" if m else json.loads(out)


def heredoc(script: str, start: str, end: str) -> str:
    m = re.search(rf"{re.escape(start)}\n(.*?)\n{re.escape(end)}\n", script, re.DOTALL)
    assert m, start
    return m.group(1) + "\n"


class InfraRepoChecksTest(unittest.TestCase):
    """#132: the infra repo's CI, hooks and README fit a repo of Terraform."""

    def setUp(self):
        self.files = render(INFRA_REPO)

    def test_ci_has_no_placeholder_jobs(self):
        ci = yaml.safe_load(self.files[".github/workflows/ci.yml"])
        for job_id, job in ci["jobs"].items():
            for step in job.get("steps") or []:
                text = json.dumps(step)
                with self.subTest(job=job_id, step=step.get("name")):
                    self.assertNotIn("set this up", text)
                    self.assertNotIn("no stack pack", text.lower())
        self.assertFalse({"typecheck", "unit-tests", "integration-tests", "docker-build", "migration-check"} & set(ci["jobs"]))
        infra_wf = self.files[".github/workflows/infra.yml"]
        for check in ("fmt -check", "validate", "tflint", "trivy"):
            self.assertIn(check, infra_wf)

    def test_app_repo_ci_keeps_its_jobs(self):
        ci = yaml.safe_load(render(BACKEND)[".github/workflows/ci.yml"])
        self.assertIn("unit-tests", ci["jobs"])

    def test_hooks_run_the_real_commands(self):
        hooks = yaml.safe_load(self.files["lefthook.yml"])
        commands = {job["name"]: job["run"] for job in hooks["pre-commit"]["jobs"]}
        self.assertEqual(commands.get("format"), "make fmt")
        self.assertEqual(commands.get("lint"), "make lint")
        self.assertNotIn("set this up", self.files["lefthook.yml"])

    def test_readme_names_the_files_the_repo_has(self):
        readme = self.files["README.md"]
        self.assertIn("mise.toml", readme)
        self.assertIn("mise.toml", self.files)
        self.assertNotIn("a stack pack adds `make test`", readme)


class SemgrepTest(unittest.TestCase):
    """#133: the two encryption-key findings are silenced with the rule id and the reason."""

    RULES = {
        "logging.tf": "terraform.aws.security.aws-cloudwatch-log-group-unencrypted.aws-cloudwatch-log-group-unencrypted",
        "secrets.tf": "terraform.aws.security.aws-secretsmanager-secret-unencrypted.aws-secretsmanager-secret-unencrypted",
    }

    def test_each_finding_has_a_nosemgrep_with_a_reason(self):
        for f3 in F3.values():
            files = render(INFRA_REPO, F3=f3)
            for rel, rule in self.RULES.items():
                if rel not in files:
                    continue
                with self.subTest(f3=f3, file=rel):
                    lines = files[rel].splitlines()
                    marks = [i for i, line in enumerate(lines) if f"nosemgrep: {rule}" in line]
                    self.assertTrue(marks)
                    for i in marks:
                        self.assertTrue(lines[i + 1].startswith("resource "), lines[i + 1])
                        self.assertRegex("\n".join(lines[max(0, i - 4) : i]), r"(?i)kms|key")

    @unittest.skipUnless(os.environ.get("SEMGREP") == "1" and shutil.which("uvx"), "set SEMGREP=1 with uvx on PATH")
    def test_the_generated_infra_repo_passes_its_own_scan(self):
        for f3 in (F3["ecs"], F3["ec2"], F3["eks"], F3["lambda"]):
            with self.subTest(f3=f3), tempfile.TemporaryDirectory() as tmp:
                write_tree(render(INFRA_REPO, F3=f3), Path(tmp))
                subprocess.run(["git", "init", "-q", tmp], check=True)
                subprocess.run(["git", "-C", tmp, "add", "-A"], check=True)
                r = subprocess.run(SEMGREP, cwd=tmp, capture_output=True, text=True, timeout=900)
                self.assertEqual(r.returncode, 0, r.stdout[-4000:] + r.stderr[-4000:])


class LockFileTest(unittest.TestCase):
    """#134: no lock file is generated (it needs the registry), so the first steps say to make and commit both."""

    def test_first_steps_say_to_lock_and_commit_both_roots(self):
        files = render(INFRA_REPO)
        self.assertNotIn(".terraform.lock.hcl", files)
        first_day = files["README.md"].split("First day", 1)[1]
        self.assertIn("make lock", first_day)
        self.assertIn("`.terraform.lock.hcl`", first_day)
        self.assertIn("`bootstrap/.terraform.lock.hcl`", first_day)
        self.assertRegex(files["Makefile"], r"(?m)^\t\$\(TF\) -chdir=\$\(TF_DIR\)/bootstrap providers lock ")


class ProcessorTypeTest(unittest.TestCase):
    """#135: the images are built for the processor type of the servers the infra starter makes."""

    @staticmethod
    def server_arch(files: dict) -> str:
        compute = "\n".join(c for rel, c in files.items() if rel.startswith("compute-"))
        return "arm64" if re.search(r"(?i)arm_?64|t4g\.", compute) else "amd64"

    def test_every_aws_hosting_option_builds_for_its_servers(self):
        for key, f3 in F3.items():
            with self.subTest(f3=key):
                arch = self.server_arch(render(INFRA_REPO, F3=f3))
                self.assertEqual(arch, INFRA["architecture"]["aws"])
                values = deploy.deploy_values(BACKEND, generate.packs_of(BACKEND, profile(F3=f3), PACKS), confirmed_answers(profile(F3=f3)))
                self.assertEqual(values["pack.deploy_platform"], f"linux/{arch}")
                wf = yaml.safe_load(render(BACKEND, F3=f3)[".github/workflows/deploy.yml"])
                build = wf["jobs"].get("build")
                if build:
                    self.assertEqual(build["runs-on"], "ubuntu-24.04-arm" if arch == "arm64" else "ubuntu-latest")
                    push = next(s for s in build["steps"] if "docker/build-push-action" in s.get("uses", ""))
                    self.assertEqual(push["with"]["platforms"], f"linux/{arch}")

    def test_every_cloud_names_its_processor_type(self):
        self.assertEqual(set(deploy.CLOUDS.values()), set(INFRA["architecture"]))

    def test_a_cloud_with_no_processor_type_says_what_to_add(self):
        data = {k: v for k, v in INFRA.items() if k != "architecture"} | {"architecture": {}}
        answers = confirmed_answers(profile(F3=F3["ecs"]))
        with unittest.mock.patch.object(infra, "load", return_value=data):
            with self.assertRaisesRegex(ValueError, r"data/infra\.yaml `architecture` has no entry for aws"):
                deploy.deploy_values(BACKEND, generate.packs_of(BACKEND, profile(F3=F3["ecs"]), PACKS), answers)

    def test_app_names_are_identifiers(self):
        served = generate.packs_of(BACKEND, profile(**EC2), PACKS)
        values = deploy.deploy_values(BACKEND, served, confirmed_answers(profile(**EC2)))
        for app in values["pack.deploy_apps"].split():
            self.assertRegex(app, r"^[a-z][a-z0-9_]*$")

    def test_other_clouds_build_amd64(self):
        for cloud in ("GCP", "Azure"):
            with self.subTest(cloud=cloud):
                wf = yaml.safe_load(render(BACKEND, F2=cloud)[".github/workflows/deploy.yml"])
                build = wf["jobs"]["build"]
                self.assertEqual(build["runs-on"], "ubuntu-latest")
                push = next(s for s in build["steps"] if "docker/build-push-action" in s.get("uses", ""))
                self.assertEqual(push["with"]["platforms"], "linux/amd64")


class Ec2ReleaseTest(unittest.TestCase):
    """#136: each app repo sets and restarts only its own apps on the server, one release at a time."""

    # The server's compose file as the current starter writes it: one ${<APP>_IMAGE} per app.
    COMPOSE = "services:\n  backend:\n    image: ${BACKEND_IMAGE:-x}\n  web:\n    image: ${WEB_IMAGE:-x}\n"

    def run_release(self, repo, tag, server: Path, log: Path, action="release", ok=True, fail_pull=False, refs=None):
        script = render(repo, **EC2)["scripts/deploy/ec2.sh"]
        with tempfile.TemporaryDirectory() as tmp:
            sent = Path(tmp) / "sent.json"
            images = Path(tmp) / "images"
            images.mkdir()
            app = "backend" if repo is BACKEND else "web"
            for name, ref in (refs or {app: f"1.dkr.ecr.ap-south-1.amazonaws.com/slotwise-{app}:{tag}"}).items():
                (images / name).write_text(ref + "\n")
            env = fakes(
                Path(tmp) / "bin",
                aws=f"""case "$*" in
  *send-command*) while [ "$1" != --parameters ]; do shift; done; printf '%s' "$2" > {sent}; echo cmd-1 ;;
  *list-command-invocations*) echo Success ;;
esac
""",
                sleep="exit 0\n",
            )
            (Path(tmp) / "ec2.sh").write_text(script)
            r = subprocess.run(
                ["bash", str(Path(tmp) / "ec2.sh"), action],
                env={
                    **env,
                    "REGISTRY": "1.dkr.ecr.ap-south-1.amazonaws.com",
                    "IMAGES": str(images),
                    "TAG": tag,
                    "ENVIRONMENT": "staging",
                    "AWS_REGION": "ap-south-1",
                },
                capture_output=True,
                text=True,
                timeout=60,
            )
            if not ok and not sent.exists():
                return r
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            remote = json.loads(sent.read_text())["commands"][0].replace("cd /opt/slotwise", f"cd {server}")
            if not (server / "docker-compose.yml").exists():
                (server / "docker-compose.yml").write_text(self.COMPOSE)
            server_env = fakes(
                Path(tmp) / "server-bin",
                aws="echo token\n",
                docker=f'[ "$1" = login ] && {{ cat > /dev/null; exit 0; }}; echo "docker $*" >> {log}\n'
                + ('case "$*" in *" pull "*) exit 1 ;; esac\n' if fail_pull else ""),
                flock=f'echo "flock $*" >> {log}\n',
            )
            r = subprocess.run(["bash", "-c", remote], env=server_env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
            return r

    def test_two_repos_keep_each_others_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            server, log = Path(tmp) / "server", Path(tmp) / "docker.log"
            server.mkdir()
            (server / "release.env").write_text("WEB_IMAGE=reg/slotwise-web:w0\n")
            self.run_release(BACKEND, "b1", server, log)
            self.run_release(WEB, "w1", server, log)
            release = dict(line.split("=", 1) for line in (server / "release.env").read_text().split())
            registry = "1.dkr.ecr.ap-south-1.amazonaws.com"
            self.assertEqual(release, {"BACKEND_IMAGE": f"{registry}/slotwise-backend:b1", "WEB_IMAGE": f"{registry}/slotwise-web:w1"})
            before_b1 = next((server / "releases").glob("*-b1.env")).read_text()
            self.assertTrue(before_b1.startswith("# before backend=b1\n"), before_b1)
            self.assertIn("WEB_IMAGE=reg/slotwise-web:w0", before_b1)
            self.assertIn(
                "BACKEND_IMAGE=1.dkr.ecr.ap-south-1.amazonaws.com/slotwise-backend:b1",
                next((server / "releases").glob("*-w1.env")).read_text(),
            )
            calls = log.read_text().splitlines()
            self.assertEqual(sum(c.startswith("flock") for c in calls), 2)
            pulls = [c for c in calls if " pull " in c]
            self.assertTrue(pulls[0].endswith("pull backend") and pulls[1].endswith("pull web"), pulls)
            ups = [c for c in calls if " up " in c]
            self.assertTrue(ups[0].endswith("up -d --no-deps backend") and ups[1].endswith("up -d --no-deps web"), ups)

    def test_releases_keep_the_last_twenty(self):
        with tempfile.TemporaryDirectory() as tmp:
            server, log = Path(tmp) / "server", Path(tmp) / "docker.log"
            (server / "releases").mkdir(parents=True)
            for i in range(25):
                (server / "releases" / f"20260101T0000{i:02d}Z-old{i}.env").write_text("x\n")
            self.run_release(BACKEND, "b1", server, log)
            kept = sorted(f.name for f in (server / "releases").iterdir())
            self.assertEqual(len(kept), 20)
            self.assertTrue(kept[-1].endswith("-b1.env"), kept)
            self.assertEqual(kept[0], "20260101T000006Z-old6.env")

    def test_a_failed_secrets_read_leaves_the_release_as_it_was(self):
        with tempfile.TemporaryDirectory() as tmp:
            server, log = Path(tmp) / "server", Path(tmp) / "docker.log"
            server.mkdir()
            (server / "release.env").write_text("BACKEND_IMAGE=reg/slotwise-backend:b0\n")
            (server / "refresh-secrets.sh").write_text("#!/bin/bash\necho 'error: could not read' >&2\nexit 1\n")
            (server / "refresh-secrets.sh").chmod(0o700)
            self.run_release(BACKEND, "b1", server, log, ok=False)
            self.assertEqual((server / "release.env").read_text(), "BACKEND_IMAGE=reg/slotwise-backend:b0\n")
            self.assertFalse((server / "releases").exists())
            self.assertFalse([c for c in log.read_text().splitlines() if " pull " in c or " up " in c])

    def test_a_failed_pull_leaves_the_release_as_it_was(self):
        with tempfile.TemporaryDirectory() as tmp:
            server, log = Path(tmp) / "server", Path(tmp) / "docker.log"
            server.mkdir()
            (server / "release.env").write_text("BACKEND_IMAGE=reg/slotwise-backend:b0\n")
            self.run_release(BACKEND, "b1", server, log, ok=False, fail_pull=True)
            self.assertEqual((server / "release.env").read_text(), "BACKEND_IMAGE=reg/slotwise-backend:b0\n")

    def test_a_release_by_digest_sets_the_digest(self):
        digest = "sha256:" + "a" * 64
        ref = f"1.dkr.ecr.ap-south-1.amazonaws.com/slotwise-backend@{digest}"
        with tempfile.TemporaryDirectory() as tmp:
            server, log = Path(tmp) / "server", Path(tmp) / "docker.log"
            server.mkdir()
            (server / "release.env").write_text("REGISTRY=old\nBACKEND_TAG=b0\nWEB_IMAGE=reg/slotwise-web:w0\n")
            self.run_release(BACKEND, "c" * 40, server, log, refs={"backend": ref})
            # REGISTRY stays: another repo's apps on an older server may still read it.
            self.assertEqual((server / "release.env").read_text(), f"REGISTRY=old\nWEB_IMAGE=reg/slotwise-web:w0\nBACKEND_IMAGE={ref}\n")

    def test_a_server_with_an_older_compose_file_is_refused(self):
        # A server the older starter made reads ${REGISTRY}/...:${<APP>_TAG}: a release by image would start nothing new.
        for action in ("release", "migrate"):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as tmp:
                server, log = Path(tmp) / "server", Path(tmp) / "docker.log"
                server.mkdir()
                (server / "docker-compose.yml").write_text(
                    "services:\n  backend:\n    image: ${REGISTRY}/slotwise-backend:${BACKEND_TAG}\n"
                )
                (server / "release.env").write_text("REGISTRY=old\nBACKEND_TAG=b0\n")
                r = self.run_release(BACKEND, "b1", server, log, action=action, ok=False)
                self.assertIn("BACKEND_IMAGE", r.stderr)
                self.assertIn("docs/deploy.md", r.stderr)
                self.assertEqual((server / "release.env").read_text(), "REGISTRY=old\nBACKEND_TAG=b0\n")
                self.assertFalse(log.exists() and [c for c in log.read_text().splitlines() if " pull " in c])

    def test_a_release_refuses_a_reference_that_is_not_an_image(self):
        for ref in ("reg/slotwise-backend@sha256:short", "reg/slotwise-backend:b1;rm -rf /", "", "reg/other:b1"):
            with self.subTest(ref=ref), tempfile.TemporaryDirectory() as tmp:
                server, log = Path(tmp) / "server", Path(tmp) / "docker.log"
                server.mkdir()
                r = self.run_release(BACKEND, "b1", server, log, ok=False, refs={"backend": ref})
                self.assertNotEqual(r.returncode, 0)

    def test_a_release_needs_every_app_of_the_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            server, log = Path(tmp) / "server", Path(tmp) / "docker.log"
            server.mkdir()
            r = self.run_release(BACKEND, "b1", server, log, ok=False, refs={"web": "reg/slotwise-web:w1"})
            self.assertNotEqual(r.returncode, 0)

    def test_server_compose_has_one_image_per_app(self):
        user_data = render(INFRA_REPO, **EC2)["templates/ec2-user-data.sh.tftpl"]
        self.assertIn("$${${upper(app)}_IMAGE:-", user_data)
        self.assertNotIn("_TAG", user_data)

    def test_rollback_uses_the_release_step_and_names_its_apps(self):
        files = render(BACKEND, **EC2)
        self.assertIn("scripts/deploy/ec2.sh release", files[".github/workflows/rollback.yml"])
        self.assertIn("up -d --no-deps backend", files["docs/runbooks/rollback.md"])
        # #176: a release file saved before deploy by digest holds `<APP>_TAG` lines the compose file ignores.
        runbook = files["docs/runbooks/rollback.md"]
        self.assertIn("_TAG", runbook)
        self.assertIn("Servers made before deploy by digest", runbook)


class Ec2MetadataTest(unittest.TestCase):
    """2026-12-30 decision: the apps' containers cannot reach the instance metadata service, so they cannot use the
    server's role, which may read every app's secrets. Only the host (refresh-secrets.sh, the ECR login) uses it."""

    def test_containers_cannot_reach_the_metadata_service(self):
        compute = render(INFRA_REPO, **EC2)["compute-ec2-caddy.tf"]
        self.assertIn("http_put_response_hop_limit = 1", compute)
        self.assertNotIn("hop_limit = 2", compute)

    def test_no_file_claims_each_app_reads_only_its_secrets(self):
        # On EC2 the server's role may read every app's secrets (#171): no generated file may say otherwise.
        files = render(INFRA_REPO, **EC2)
        for rel, text in files.items():
            with self.subTest(rel=rel):
                self.assertNotIn("app reads only its own", text)
                self.assertNotIn("TODO when one does", text)


@unittest.skipUnless(shutil.which("terraform"), "needs terraform on PATH (templatefile)")
class BootTest(unittest.TestCase):
    """#137 and #138: the server's boot script, as Terraform renders it."""

    APPS = {
        "backend": {"port": 8000, "health_path": "/healthz", "env": {"LOG_FORMAT": "json"}},
        "web": {"port": 3000, "health_path": "/healthz", "env": {"API_PROXY_TARGET": "http://backend:8000"}},
    }
    SECRETS = {
        "backend": {"APP_SECRET_KEY": "arn:secret:backend/APP_SECRET_KEY", "STRIPE_KEY": "arn:secret:backend/STRIPE_KEY"},
        "web": {},
    }

    @classmethod
    def setUpClass(cls):
        cls.tftpl = render(INFRA_REPO, **EC2)["templates/ec2-user-data.sh.tftpl"]
        cls.boot = boot_script(cls.tftpl, cls.APPS, cls.SECRETS)

    def test_an_empty_secret_does_not_stop_the_boot(self):
        refresh = heredoc(self.boot, "cat > refresh-secrets.sh <<'SECRETS'", "SECRETS")
        with tempfile.TemporaryDirectory() as tmp:
            env = fakes(
                Path(tmp) / "bin",
                aws="""for a in "$@"; do case "$a" in
  *STRIPE_KEY*) echo "ResourceNotFoundException: Secrets Manager can't find the specified secret value" >&2; exit 254 ;;
  *APP_SECRET_KEY*) echo s3cret; exit 0 ;;
esac; done; exit 1
""",
            )
            server = Path(tmp) / "server"
            server.mkdir()
            (server / "refresh-secrets.sh").write_text(refresh)
            r = subprocess.run(["bash", str(server / "refresh-secrets.sh")], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("STRIPE_KEY of backend has no value yet", r.stderr)
            self.assertEqual((server / "backend.env").read_text(), 'APP_SECRET_KEY="s3cret"\n')
            self.assertEqual((server / "web.env").read_text(), "")
            self.assertEqual(oct((server / "backend.env").stat().st_mode & 0o777), "0o600")

    def run_refresh(self, aws: str, old: str | None = None):
        refresh = heredoc(self.boot, "cat > refresh-secrets.sh <<'SECRETS'", "SECRETS")
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        env = fakes(Path(tmp) / "bin", aws=aws, sleep="exit 0")
        server = Path(tmp) / "server"
        server.mkdir()
        if old is not None:
            (server / "backend.env").write_text(old)
        (server / "refresh-secrets.sh").write_text(refresh)
        r = subprocess.run(["bash", str(server / "refresh-secrets.sh")], env=env, capture_output=True, text=True)
        return r, server

    def test_a_secret_that_cannot_be_read_keeps_the_old_file_and_fails(self):
        r, server = self.run_refresh(
            """for a in "$@"; do case "$a" in
  *STRIPE_KEY*) echo "An error occurred (AccessDeniedException) when calling the GetSecretValue operation" >&2; exit 254 ;;
  *APP_SECRET_KEY*) echo s3cret; exit 0 ;;
esac; done; exit 1
""",
            old='APP_SECRET_KEY="old"\nSTRIPE_KEY="old"\n',
        )
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("could not read the secret STRIPE_KEY of backend: An error occurred (AccessDeniedException)", r.stderr)
        self.assertIn("kept the old backend.env", r.stderr)
        self.assertEqual((server / "backend.env").read_text(), 'APP_SECRET_KEY="old"\nSTRIPE_KEY="old"\n')
        self.assertEqual((server / "web.env").read_text(), "")
        self.assertEqual(sorted(f.name for f in server.iterdir()), ["backend.env", "refresh-secrets.sh", "web.env"])

    def test_a_failure_that_passes_on_a_retry_is_not_an_error(self):
        r, server = self.run_refresh(
            """count=$(cat "$0.n" 2> /dev/null || echo 0); echo $((count + 1)) > "$0.n"
[ "$count" -lt 2 ] && { echo "ThrottlingException: Rate exceeded" >&2; exit 254; }
echo v; exit 0
"""
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((server / "backend.env").read_text(), 'APP_SECRET_KEY="v"\nSTRIPE_KEY="v"\n')

    def test_secret_values_are_escaped_for_the_env_file(self):
        r, server = self.run_refresh("""printf '%s\\n' 'a"b$c\\d' "e'f"; exit 0
""")
        self.assertEqual(r.returncode, 0, r.stderr)
        line = "a\\\"b\\$c\\\\d\\ne'f"
        self.assertEqual((server / "backend.env").read_text().splitlines()[0], f'APP_SECRET_KEY="{line}"')

    @unittest.skipUnless(shutil.which("docker"), "needs docker compose (config only, starts nothing)")
    def test_compose_reads_the_escaped_values_back(self):
        r, server = self.run_refresh("""printf '%s\\n' 'a"b$c\\d' "e'f"; exit 0
""")
        apps = {"backend": {"port": 8000, "health_path": "/healthz", "env": {"NOTE": 'say "hi" $HOME'}}}
        compose = heredoc(boot_script(self.tftpl, apps, self.SECRETS), "cat > docker-compose.yml <<'COMPOSE'", "COMPOSE")
        (server / "docker-compose.yml").write_text(compose)
        out = subprocess.run(
            ["docker", "compose", "-p", "envcheck", "--env-file", os.devnull, "config", "--format", "json"],
            cwd=server,
            capture_output=True,
            text=True,
            env={**os.environ, "REGISTRY": "r"},
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        environment = json.loads(out.stdout)["services"]["backend"]["environment"]
        unescape = lambda v: v.replace("$$", "$")  # noqa: E731  (config prints $ as $$)
        self.assertEqual(unescape(environment["APP_SECRET_KEY"]), "a\"b$c\\d\ne'f")
        self.assertEqual(unescape(environment["NOTE"]), 'say "hi" $HOME')

    def test_a_failed_secrets_read_at_first_boot_still_starts_caddy(self):
        boot = boot_script(self.tftpl, self.APPS, self.SECRETS, image_tag="abc")
        tail = boot[boot.index("chmod 700 refresh-secrets.sh") :]
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "docker.log"
            env = fakes(Path(tmp) / "bin", aws="exit 0\n", docker=f'echo "docker $*" >> {log}\n')
            server = Path(tmp) / "server"
            server.mkdir()
            (server / "refresh-secrets.sh").write_text("#!/bin/bash\nexit 1\n")
            r = subprocess.run(
                ["bash", "-c", tail.replace("chmod 700 refresh-secrets.sh", "chmod 700 refresh-secrets.sh", 1)],
                cwd=server,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("the apps start at the first deploy", r.stderr)
            ups = [c for c in log.read_text().splitlines() if " up " in c]
            self.assertEqual(ups, ["docker compose --env-file release.env up -d caddy"])
            self.assertEqual(sorted(f.name for f in server.glob("*.env")), ["backend.env", "release.env", "web.env"])

    def test_secrets_are_read_again_at_each_deploy(self):
        self.assertIn("./refresh-secrets.sh", self.boot)
        self.assertIn("refresh-secrets.sh", render(BACKEND, **EC2)["scripts/deploy/ec2.sh"])

    def test_compose_gives_each_app_its_settings_and_only_its_secrets(self):
        compose = yaml.safe_load(heredoc(self.boot, "cat > docker-compose.yml <<'COMPOSE'", "COMPOSE"))
        services = compose["services"]
        self.assertEqual(services["web"]["environment"], {"API_PROXY_TARGET": "http://backend:8000"})
        self.assertEqual(services["backend"]["environment"], {"LOG_FORMAT": "json"})
        self.assertEqual(services["backend"]["env_file"], "backend.env")
        self.assertEqual(services["web"]["env_file"], "web.env")
        self.assertEqual(services["web"]["image"], "${WEB_IMAGE:-slotwise-web:not-deployed-yet}")

    def test_first_boot_without_a_release_starts_caddy_only(self):
        self.assertIn("up -d caddy", self.boot)
        released = boot_script(self.tftpl, self.APPS, self.SECRETS, image_tag="abc")
        self.assertIn("printf '%s_IMAGE=%s\\n' 'BACKEND' '123456789012.dkr.ecr.ap-south-1.amazonaws.com/slotwise-backend:abc'", released)


class ServerSettingsTest(unittest.TestCase):
    """#138: the settings each app needs on the server come from data/infra.yaml, and its secrets stay its own."""

    APPS = {"backend": {"port": 8000, "health_path": "/healthz"}, "web": {"port": 3000, "health_path": "/healthz"}}

    def test_web_apps_that_proxy_the_api_get_its_address(self):
        for web in ("react-vite", "vue-vite", "angular", "sveltekit", "nuxt", "nextjs"):
            with self.subTest(web=web):
                env = infra.server_env(self.APPS, {"backend": "fastapi", "web": web}, {})
                self.assertEqual(env["web"]["API_PROXY_TARGET"], "http://backend:8000")

    def test_backend_settings_follow_the_answers_and_the_pack(self):
        answers = confirmed_answers(profile())
        self.assertEqual(infra.server_env(self.APPS, {"backend": "fastapi"}, answers)["backend"], {"LOG_FORMAT": "json"})
        self.assertNotIn("backend", infra.server_env(self.APPS, {"backend": "fastapi"}, confirmed_answers(profile(F13=None))))
        for pack in ("go", "rust", "fastify"):
            self.assertEqual(infra.server_env(self.APPS, {"backend": pack}, {})["backend"]["TRUST_PROXY"], "true")
        self.assertEqual(infra.server_env(self.APPS, {"backend": "spring-boot"}, {})["backend"]["FORWARD_HEADERS_STRATEGY"], "native")

    def test_the_rendered_infra_passes_them_and_scopes_the_secrets(self):
        files = render(INFRA_REPO, **EC2)
        variables = files["variables.tf"]
        self.assertIn('env = { API_PROXY_TARGET = "http://backend:8000" }', variables)
        self.assertIn('backend = ["APP_SECRET_KEY"]', variables)
        self.assertIn("if local.app_secret_list[key].app == app", files["compute-ec2-caddy.tf"])
        ecs = render(INFRA_REPO)["compute-ecs-fargate.tf"]
        self.assertIn("if local.app_secret_list[key].app == each.key", ecs)


class PerformanceJobTest(unittest.TestCase):
    """#140: the performance job is skipped with a notice when nothing was deployed, and fails without APP_URL."""

    def setUp(self):
        wf = yaml.safe_load(render(BACKEND)[".github/workflows/deploy-main.yml"])
        self.steps = wf["jobs"]["performance"]["steps"]
        deploy_wf = yaml.safe_load(render(BACKEND)[".github/workflows/deploy.yml"])
        on = deploy_wf.get("on", deploy_wf.get(True))
        self.assertEqual(on["workflow_call"]["outputs"]["deployed"]["value"], "${{ jobs.config.outputs.ready }}")

    def run_step(self, step, env) -> tuple[subprocess.CompletedProcess, str]:
        with tempfile.NamedTemporaryFile("r") as out:
            r = subprocess.run(
                ["bash", "-e", "-c", step["run"]], env={**os.environ, **env, "GITHUB_OUTPUT": out.name}, capture_output=True, text=True
            )
            return r, Path(out.name).read_text()

    def test_nothing_deployed_skips_with_a_notice(self):
        first = self.steps[0]
        self.assertEqual(first["id"], "deployed")
        r, out = self.run_step(first, {"DEPLOYED": "false"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("::notice", r.stdout)
        self.assertIn("ready=false", out)
        self.assertIn("ready=true", self.run_step(first, {"DEPLOYED": "true"})[1])
        for step in self.steps[1:]:
            self.assertEqual(step.get("if"), "steps.deployed.outputs.ready == 'true'", step.get("name") or step.get("uses"))

    def test_a_deploy_without_app_url_still_fails(self):
        p95 = next(s for s in self.steps if s.get("name") == "API p95")
        r, _ = self.run_step(p95, {"APP_URL": ""})
        self.assertEqual(r.returncode, 1)
        self.assertIn("APP_URL not set", r.stdout)


class DatabaseVersionTest(unittest.TestCase):
    """#142: local development, CI and the cloud run the same database major version."""

    KNOWN = {"mysql": "RDS MySQL 8.4 is not confirmed yet (docs/research/2026-12-27-infra-starter.md, addendum)"}

    def test_compose_ci_and_cloud_agree(self):
        compose = yaml.safe_load((ROOT / "data" / "compose-services.yaml").read_text())
        images = {}
        for service in compose["services"].values() if isinstance(compose.get("services"), dict) else compose["services"]:
            m = re.match(r"(postgres|mysql):(\d+(?:\.\d+)?)", str(service.get("image", "")))
            if m:
                images[m.group(1)] = m.group(2)
        ci = (ROOT / "templates/common/.github/workflows/ci.yml.tmpl").read_text()
        self.assertTrue(images)
        for engine, major in images.items():
            with self.subTest(engine=engine):
                cloud = next(d for d in INFRA["databases"].values() if d["engine"] == engine)
                if engine in self.KNOWN:
                    self.assertNotEqual(str(cloud["version"]), major, "the exception is gone: drop it")
                    continue
                self.assertEqual(str(cloud["version"]), major)
                self.assertEqual(str(cloud["gcp"]), f"POSTGRES_{major}" if engine == "postgres" else cloud["gcp"])
                self.assertEqual(str(cloud["azure"]).split(".")[0], major)
                for ci_major in re.findall(rf"image: {engine}:(\d+)", ci):
                    self.assertEqual(ci_major, major)


class BudgetTagTest(unittest.TestCase):
    """#151: the budget names the cost tag the providers set, and the README says to turn it on."""

    def test_budget_and_readme_say_environment(self):
        files = render(INFRA_REPO)
        self.assertIn("`Environment`", files["budget.tf"])
        self.assertRegex(files["providers.tf"], r"Environment\s+= var.environment")
        first_day = files["README.md"].split("First day", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(first_day, r"activate `Environment` as a cost allocation tag")


class NoMigrationTest(unittest.TestCase):
    """#155: a backend pack that names no migration command gets no promise of one, and a TODO instead."""

    def test_every_backend_pack_without_a_migrate_command(self):
        found = backend_packs_without_migrate()
        self.assertIn("rust", found)
        for pack_id, d2 in found.items():
            for f3 in (F3["ecs"], F3["ec2"]):
                with self.subTest(pack=pack_id, f3=f3):
                    files = render(dict(BACKEND, stack=d2), D2=d2, F3=f3)
                    header = files[".github/workflows/deploy.yml"].split("\non:", 1)[0]
                    self.assertNotRegex(header.lower(), r"\bmigrates\b|backs up the database")
                    self.assertIn("TODO: no backup and no migration step:", header)
                    for rel in ("README.md", "docs/deploy.md", "docs/runbooks/deploy.md"):
                        self.assertIn(f"the {pack_id} pack names no migration command", files[rel], rel)
                    self.assertNotIn("migrated,", files["docs/runbooks/deploy.md"])
                    if "scripts/deploy/ec2.sh" in files:
                        self.assertIn("usage: scripts/deploy/ec2.sh release}", files["scripts/deploy/ec2.sh"])

    def test_a_pack_with_a_migrate_command_keeps_it(self):
        files = render(BACKEND, **EC2)
        self.assertNotIn("names no migration command", files["README.md"])
        self.assertIn("release|migrate", files["scripts/deploy/ec2.sh"])


class RollbackTest(unittest.TestCase):
    """#160: production rolls back only to a commit on the default branch, as the deploy does."""

    def test_production_needs_a_commit_on_the_default_branch(self):
        for f3 in (F3["ecs"], F3["ec2"]):
            with self.subTest(f3=f3):
                wf = yaml.safe_load(render(BACKEND, F3=f3)[".github/workflows/rollback.yml"])
                config = wf["jobs"]["config"]
                text = json.dumps(config["steps"])
                self.assertIn("fetch-depth", text)
                self.assertIn("git merge-base --is-ancestor", text)
                self.assertIn("^[0-9a-f]{40}$", text)

    def test_adr_says_whether_environments_share_a_registry(self):
        adr = (ROOT / "docs/adr/0026-deploy-and-review-workflows.md").read_text()
        self.assertRegex(adr, r"(?i)one registry for every environment[^\n]*Reason:")
        self.assertIn("0048-production-deploys-by-digest.md", adr)
        self.assertIn("Status: Accepted", (ROOT / "docs/adr/0048-production-deploys-by-digest.md").read_text())


def steps_named(job: dict) -> dict:
    return {s.get("name") or s.get("uses", "").split("@")[0]: s for s in job["steps"]}


TARGETS = {
    "ecs": {"F3": F3["ecs"]},
    "ec2": EC2,
    "express": {"F3": F3["paas"]},
    "cloudrun": {"F2": "GCP"},
    "aca": {"F2": "Azure"},
}
DIGEST = "sha256:" + "d" * 64
RECORD_KEY = "0123456789abcdef" * 4  # IMAGE_RECORD_KEY in the tests (ADR 0053)
REPO_ID = "4242"


def record_mac(commit, app, digest, key=RECORD_KEY, repo_id=REPO_ID) -> str:
    """The signature a production build writes beside a recorded digest (ADR 0053)."""
    message = f"buildstrata-image-record/1\n{repo_id}\nproduction\n{commit}\n{app}\n{digest}\n"
    return hmac.new(bytes.fromhex(key), message.encode(), hashlib.sha256).hexdigest()


class DigestDeployTest(unittest.TestCase):
    """#160: production deploys the digest its own build produced and recorded, never a tag (ADR 0048)."""

    def test_every_build_records_its_digest(self):
        for target, answers in TARGETS.items():
            with self.subTest(target=target):
                wf = yaml.safe_load(render(BACKEND, **answers)[".github/workflows/deploy.yml"])
                steps = steps_named(wf["jobs"]["build"])
                build = steps["docker/build-push-action"]
                self.assertEqual(build["id"], "build")
                self.assertNotIn(":${{ needs.config.outputs.sha }}", build["with"]["tags"])
                self.assertIn(":${{ env.IMAGE_TAG }}", build["with"]["tags"])
                upload = steps["actions/upload-artifact"]
                self.assertEqual(
                    upload["with"]["name"], "image-${{ inputs.environment }}-${{ needs.config.outputs.sha }}-${{ matrix.app }}"
                )
                self.assertEqual(upload["with"]["if-no-files-found"], "error")
                self.assertIn("steps.build.outputs.digest", json.dumps(steps["Record the digest"]))

    def test_production_tags_its_own_build_and_never_reuses_one(self):
        # The tag is the build job's: a re-run of a failed build has a new attempt, so a new tag (tags never move).
        wf = yaml.safe_load(render(BACKEND)[".github/workflows/deploy.yml"])
        tag = wf["jobs"]["build"]["env"]["IMAGE_TAG"]
        self.assertIn("inputs.environment == 'production'", tag)
        self.assertIn("'{0}-production-{1}-{2}', needs.config.outputs.sha, github.run_id, github.run_attempt", tag)
        self.assertTrue(tag.endswith("|| needs.config.outputs.sha }}"), tag)
        self.assertNotIn("tag", wf["jobs"]["config"]["outputs"])
        built = steps_named(wf["jobs"]["build"])["Is this commit built already?"]
        self.assertIn("production", json.dumps(built))

    def run_config(self, env: str, workflow_sha: str):
        """Runs the config job's check with a fake git: only the commit "b" * 40 is off the default branch."""
        wf = yaml.safe_load(render(BACKEND)[".github/workflows/deploy.yml"])
        run = steps_named(wf["jobs"]["config"])["Check the settings"]["run"]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            git = f"""case "$1" in
  rev-parse) echo {"c" * 40} ;;
  merge-base) [ "$3" != {"b" * 40} ] ;;
esac
"""
            r = subprocess.run(
                ["bash", "-c", run],
                env={
                    **fakes(Path(tmp) / "bin", git=git),
                    "GITHUB_OUTPUT": str(out),
                    "ENVIRONMENT": env,
                    "WORKFLOW_SHA": workflow_sha,
                    "DEFAULT_BRANCH": "main",
                    "SETTING": "x",
                    "SETTING_NAME": "AWS_REGION",
                },
                capture_output=True,
                text=True,
                timeout=30,
            )
            return r, (out.read_text() if out.exists() else "")

    def test_production_starts_only_from_the_default_branchs_workflow(self):
        # Its record would be refused at rollback (images.sh recorded): say so now, not during an incident.
        r, _ = self.run_config("production", "b" * 40)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--ref main", r.stdout)
        for env, sha in (("production", "c" * 40), ("staging", "b" * 40)):
            with self.subTest(env=env):
                r, out = self.run_config(env, sha)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("ready=true", out)
        wf = yaml.safe_load(render(BACKEND)[".github/workflows/deploy.yml"])
        check = steps_named(wf["jobs"]["config"])["Check the settings"]
        self.assertEqual(check["env"]["WORKFLOW_SHA"], "${{ github.sha }}")

    def run_rollback_check(self, env: str, ref: str, tag: str = "c" * 40):
        """Runs rollback.yml's check with a fake git: only the commit "b" * 40 is off the default branch (#175)."""
        wf = yaml.safe_load(render(BACKEND)[".github/workflows/rollback.yml"])
        run = steps_named(wf["jobs"]["config"])["Check"]["run"]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            git = f"""case "$1" in
  merge-base) [ "$3" != {"b" * 40} ] ;;
esac
"""
            r = subprocess.run(
                ["bash", "-c", run],
                env={
                    **fakes(Path(tmp) / "bin", git=git),
                    "GITHUB_OUTPUT": str(out),
                    "GITHUB_REF": ref,
                    "ENVIRONMENT": env,
                    "TAG": tag,
                    "DEFAULT_BRANCH": "main",
                    "SETTING": "x",
                    "SETTING_NAME": "AWS_REGION",
                },
                capture_output=True,
                text=True,
                timeout=30,
            )
            return r, (out.read_text() if out.exists() else "")

    def test_production_rollback_starts_only_from_the_default_branch(self):
        r, _ = self.run_rollback_check("production", "refs/heads/my-branch")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--ref main", r.stdout)
        r, _ = self.run_rollback_check("production", "refs/heads/main", tag="b" * 40)
        self.assertNotEqual(r.returncode, 0, "a commit off the default branch is refused")
        for env, ref in (("production", "refs/heads/main"), ("staging", "refs/heads/my-branch")):
            with self.subTest(env=env):
                r, out = self.run_rollback_check(env, ref)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("ready=true", out)

    def test_every_deploy_takes_the_image_by_digest(self):
        for target, answers in TARGETS.items():
            with self.subTest(target=target):
                wf = yaml.safe_load(render(BACKEND, **answers)[".github/workflows/deploy.yml"])
                deploy = json.dumps(wf["jobs"]["deploy"])
                self.assertNotIn(":${{ needs.config.outputs.sha }}", deploy)
                self.assertIn("actions/download-artifact@", deploy)
                self.assertIn("scripts/deploy/images.sh built", deploy)
                migrate = json.dumps(wf["jobs"].get("migrate", {}))
                if "scripts/deploy/" in migrate:
                    self.assertIn("scripts/deploy/images.sh built", migrate)

    def test_production_builds_without_the_shared_cache(self):
        # Any run can write the GitHub Actions cache, a run of an unmerged ref included: production must not read it.
        for target, answers in TARGETS.items():
            with self.subTest(target=target):
                wf = yaml.safe_load(render(BACKEND, **answers)[".github/workflows/deploy.yml"])
                build = steps_named(wf["jobs"]["build"])["docker/build-push-action"]["with"]
                self.assertEqual(build["no-cache"], "${{ inputs.environment == 'production' }}")
                for key in ("cache-from", "cache-to"):
                    self.assertIn("inputs.environment != 'production'", build[key])

    def test_deploy_scripts_come_from_the_workflows_own_commit(self):
        # A run started from the default branch may deploy another ref: its image is built from that ref, but no
        # script of that ref runs on the runner, beside actions that hold the run's token.
        for target, answers in TARGETS.items():
            with self.subTest(target=target):
                wf = yaml.safe_load(render(BACKEND, **answers)[".github/workflows/deploy.yml"])
                for name in ("migrate", "deploy"):
                    job = wf["jobs"].get(name)
                    if not job or "scripts/deploy/" not in json.dumps(job):
                        continue
                    checkout = steps_named(job)["actions/checkout"]["with"]
                    self.assertEqual(checkout["ref"], "${{ github.sha }}", name)

    def test_actions_are_pinned(self):
        text = render(BACKEND)[".github/workflows/deploy.yml"]
        self.assertIn("actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2", text)
        self.assertIn("actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2", text)

    def test_production_rollback_reads_the_recorded_digest(self):
        for target, answers in TARGETS.items():
            with self.subTest(target=target):
                wf = yaml.safe_load(render(BACKEND, **answers)[".github/workflows/rollback.yml"])
                job = wf["jobs"]["rollback"]
                self.assertEqual(job["permissions"].get("actions"), "read")
                text = json.dumps(job)
                self.assertIn("scripts/deploy/images.sh recorded", text)
                self.assertIn("scripts/deploy/images.sh tagged", text)
                self.assertNotIn(":${{ inputs.image_tag }}", text)
                # images.sh recorded checks every record against the default branch's history (PR #182 security review).
                checkout = steps_named(job)["actions/checkout"]["with"]
                self.assertEqual(checkout.get("fetch-depth"), 0)

    def test_ecs_migration_runs_the_image_it_is_given(self):
        script = render(BACKEND)["scripts/deploy/ecs-migrate.sh"]
        self.assertIn('"${IMAGE:?}"', script)
        self.assertNotIn("$REGISTRY/$service:$TAG", script)


class ImagesScriptTest(unittest.TestCase):
    """#160: scripts/deploy/images.sh names the image each app gets, by digest where it can."""

    PREFIX = "1.dkr.ecr.ap-south-1.amazonaws.com/slotwise"

    def run_images(self, action, tmp: Path, gh: str = "exit 1\n", git: str | None = None, **env):
        script = tmp / "images.sh"
        script.write_text(render(BACKEND)["scripts/deploy/images.sh"])
        out = tmp / "out"
        scripts = {"gh": gh} if git is None else {"gh": gh, "git": git}
        r = subprocess.run(
            ["bash", str(script), action],
            env={**fakes(tmp / "bin", **scripts), "PREFIX": self.PREFIX, "OUT": str(out), **env},
            capture_output=True,
            text=True,
            timeout=60,
        )
        return r, out

    def test_built_names_each_app_by_its_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            digests = Path(tmp) / "digests"
            digests.mkdir()
            (digests / "backend").write_text(DIGEST + "\n")
            r, out = self.run_images("built", Path(tmp), DIGESTS=str(digests))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((out / "backend").read_text(), f"{self.PREFIX}-backend@{DIGEST}\n")

    def test_built_refuses_a_missing_or_bad_digest(self):
        for value in (None, "sha256:abc", "latest", DIGEST + "\nsha256:" + "e" * 64):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                digests = Path(tmp) / "digests"
                digests.mkdir()
                if value is not None:
                    (digests / "backend").write_text(value + "\n")
                r, out = self.run_images("built", Path(tmp), DIGESTS=str(digests))
                self.assertNotEqual(r.returncode, 0)
                self.assertFalse((out / "backend").exists())

    def test_tagged_names_the_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            r, out = self.run_images("tagged", Path(tmp), TAG="abc123")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((out / "backend").read_text(), f"{self.PREFIX}-backend:abc123\n")
        with tempfile.TemporaryDirectory() as tmp:
            r, _ = self.run_images("tagged", Path(tmp), TAG="a b")
            self.assertNotEqual(r.returncode, 0)

    def recorded(
        self, tmp: Path, artifacts: list, commit="c" * 40, compare="ahead", runs=None, listing_fails=False, shallow=False, key=RECORD_KEY
    ):
        """Runs `recorded` with a fake gh serving `artifacts` and, for each id, a zip holding its digest and, unless the
        artifact says otherwise, its signature (ADR 0053). A fake git answers whether a commit is on the default branch:
        `compare` for COMMIT, `runs` for the others (a status as GitHub's compare API names it: ahead or identical means
        on the branch). `key` is the IMAGE_RECORD_KEY the rollback is given."""
        import zipfile

        zips = tmp / "zips"
        zips.mkdir()
        run_lines = ""
        artifacts = [dict(a) for a in artifacts]
        for a in artifacts:
            digest, mac = a.pop("_digest"), a.pop("_mac")
            # download-fails: no zip, so the fake gh's cat fails to serve it
            with zipfile.ZipFile(zips / f"{a['id']}.{'zip' if mac != 'download-fails' else 'unserved'}", "w") as z:
                z.writestr("backend", digest + "\n")
                if mac == "valid":
                    z.writestr("backend.mac", record_mac(commit, "backend", digest) + "\n")
                elif mac == "other-key":
                    z.writestr("backend.mac", record_mac(commit, "backend", digest, key="f" * 64) + "\n")
                elif mac == "other-digest":
                    z.writestr("backend.mac", record_mac(commit, "backend", "sha256:" + "9" * 64) + "\n")
                elif mac == "empty":
                    z.writestr("backend.mac", "")
            run = a.pop("_run")
            if run is not None:
                run_lines += f'  *"actions/runs/{a["workflow_run"]["id"]} "*|*"actions/runs/{a["workflow_run"]["id"]}") echo "{run}" ;;\n'

        listing = tmp / "listing.json"
        listing.write_text(json.dumps({"total_count": len(artifacts), "artifacts": artifacts}))
        gh = f"""echo "$*" >> "{tmp}/gh.log"
[ "$1" = api ] || exit 2
case "$*" in
  *"actions/artifacts?name=image-production-{commit}-backend"*) {"exit 1" if listing_fails else f"cat {listing}"} ;;
{run_lines}  */zip*) for a in "$@"; do case "$a" in */zip) id="${{a%/zip}}"; id="${{id##*/}}" ;; esac; done; cat "{zips}/$id.zip" ;;
  *) echo "unexpected: $*" >&2; exit 2 ;;
esac
"""
        statuses = {**(runs or {}), commit: compare}
        ancestry = "".join(
            f'  "merge-base --is-ancestor {sha} refs/remotes/origin/main") exit {0 if status in ("ahead", "identical") else 1} ;;\n'
            for sha, status in statuses.items()
        )
        git = f"""echo "$*" >> "{tmp}/git.log"
case "$*" in
  "rev-parse --is-shallow-repository") echo {"true" if shallow else "false"} ;;
  "rev-parse --verify --quiet refs/remotes/origin/main^{{commit}}") echo {"a" * 40} ;;
{ancestry}  *) exit 1 ;;
esac
"""
        return self.run_images(
            "recorded",
            tmp,
            gh=gh,
            git=git,
            COMMIT=commit,
            DEFAULT_BRANCH="main",
            GITHUB_REPOSITORY="acme/slotwise-api",
            GITHUB_REPOSITORY_ID=REPO_ID,
            IMAGE_RECORD_KEY=key,
        )

    @staticmethod
    def artifact(
        id_,
        digest,
        branch="main",
        repo=1,
        head_repo=1,
        expired=False,
        created="2026-12-01T00:00:00Z",
        sha="c" * 40,
        run="push .github/workflows/deploy-production.yml",
        mac="valid",
    ):
        return {
            "id": id_,
            "name": "image-production-" + "c" * 40 + "-backend",
            "expired": expired,
            "created_at": created,
            "workflow_run": {
                "id": 900 + id_,
                "repository_id": repo,
                "head_repository_id": head_repo,
                "head_branch": branch,
                "head_sha": sha,
            },
            "_digest": digest,
            "_run": run,
            "_mac": mac,  # valid, None (no signature), other-key, other-digest, empty or download-fails
        }

    def test_recorded_checks_each_commit_once(self):
        # #176: many re-runs of one commit made many records; each was checked again.
        with tempfile.TemporaryDirectory() as tmp:
            arts = [self.artifact(20 + i, "sha256:" + "2" * 64, sha="d" * 40, created=f"2026-12-{10 + i}T00:00:00Z") for i in range(5)]
            r, _ = self.recorded(Path(tmp), arts, runs={"d" * 40: "diverged"})
            self.assertNotEqual(r.returncode, 0)
            calls = (Path(tmp) / "git.log").read_text().splitlines()
            self.assertEqual(sum(f"--is-ancestor {'d' * 40} " in c for c in calls), 1, calls)

    def test_recorded_asks_no_api_whether_a_commit_is_merged(self):
        # Security review of PR #182: the default branch's own history answers it, for free and for every record.
        with tempfile.TemporaryDirectory() as tmp:
            r, _ = self.recorded(Path(tmp), [self.artifact(14, DIGEST)])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotIn("compare/", (Path(tmp) / "gh.log").read_text())

    def test_recorded_refuses_without_the_default_branchs_full_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            r, out = self.recorded(Path(tmp), [self.artifact(14, DIGEST)], shallow=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("fetch-depth: 0", r.stdout)
            self.assertFalse((out / "backend").exists())

    def test_a_branch_named_like_a_release_cannot_crowd_out_the_real_record(self):
        # Security review of PR #182: a branch named v1-evil passed a name check for release tags. Its commits are not
        # on the default branch, so its records never reach the cap, and no API call is spent on them.
        good = "sha256:" + "1" * 64
        with tempfile.TemporaryDirectory() as tmp:
            arts = [
                self.artifact(
                    400 + i, "sha256:" + "2" * 64, branch="v1-evil", sha="f" * 40, created=f"2026-12-20T00:{i // 60:02d}:{i % 60:02d}Z"
                )
                for i in range(60)
            ]
            arts.append(self.artifact(14, good))
            r, out = self.recorded(Path(tmp), arts, runs={"f" * 40: "diverged"})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual((out / "backend").read_text(), f"{self.PREFIX}-backend@{good}\n")
            calls = (Path(tmp) / "gh.log").read_text().splitlines()
            self.assertEqual(sum("actions/runs/" in c for c in calls), 1, calls)

    def test_recorded_reads_at_most_the_newest_records(self):
        # #176: the candidates are capped, so a long history cannot run the job into the API rate limit.
        with tempfile.TemporaryDirectory() as tmp:
            arts = [
                self.artifact(
                    100 + i,
                    "sha256:" + "2" * 64,
                    run="pull_request .github/workflows/ci.yml",
                    created=f"2026-12-01T00:{i // 60:02d}:{i % 60:02d}Z",
                )
                for i in range(80)
            ]
            r, _ = self.recorded(Path(tmp), arts)
            self.assertNotEqual(r.returncode, 0)
            calls = (Path(tmp) / "gh.log").read_text().splitlines()
            self.assertLessEqual(sum("actions/runs/" in c for c in calls), 50, len(calls))

    def test_branch_records_cannot_push_the_real_one_out_of_the_cap(self):
        # Security review of PR #182: anyone who pushes a branch can make artifacts of this name. 60 of them, newer
        # than the real record, must not hide it (the cap counts only runs of the default branch or a release tag).
        good = "sha256:" + "1" * 64
        with tempfile.TemporaryDirectory() as tmp:
            arts = [
                self.artifact(
                    200 + i, "sha256:" + "2" * 64, branch=f"evil-{i}", sha="f" * 40, created=f"2026-12-20T00:{i // 60:02d}:{i % 60:02d}Z"
                )
                for i in range(60)
            ]
            arts.append(self.artifact(14, good))
            r, out = self.recorded(Path(tmp), arts, runs={"f" * 40: "diverged"})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual((out / "backend").read_text(), f"{self.PREFIX}-backend@{good}\n")

    def test_a_full_cap_says_older_records_were_not_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            arts = [
                self.artifact(
                    300 + i,
                    "sha256:" + "2" * 64,
                    run="pull_request .github/workflows/ci.yml",
                    created=f"2026-12-01T00:{i // 60:02d}:{i % 60:02d}Z",
                )
                for i in range(60)
            ]
            r, _ = self.recorded(Path(tmp), arts)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("newest 50", r.stdout)
            self.assertIn("gh workflow run deploy.yml", r.stdout)

    def test_recorded_takes_the_default_branch_record(self):
        good = "sha256:" + "1" * 64
        with tempfile.TemporaryDirectory() as tmp:
            r, out = self.recorded(
                Path(tmp),
                [
                    self.artifact(11, "sha256:" + "2" * 64, branch="evil", sha="f" * 40, created="2026-12-20T00:00:00Z"),
                    self.artifact(12, "sha256:" + "3" * 64, head_repo=2, created="2026-12-21T00:00:00Z"),
                    self.artifact(13, "sha256:" + "4" * 64, expired=True, created="2026-12-22T00:00:00Z"),
                    # A run from a tag named after the default branch has head_branch "main" but ran other code.
                    self.artifact(15, "sha256:" + "5" * 64, sha="d" * 40, created="2026-12-23T00:00:00Z"),
                    self.artifact(14, good),
                ],
                runs={"d" * 40: "diverged", "f" * 40: "diverged"},
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((out / "backend").read_text(), f"{self.PREFIX}-backend@{good}\n")

    def test_recorded_takes_a_record_from_a_later_run_on_the_default_branch(self):
        # A manual production deploy of an older commit runs from the default branch's newer head.
        good = "sha256:" + "1" * 64
        with tempfile.TemporaryDirectory() as tmp:
            r, out = self.recorded(Path(tmp), [self.artifact(14, good, sha="e" * 40)], runs={"e" * 40: "identical"})
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((out / "backend").read_text(), f"{self.PREFIX}-backend@{good}\n")

    def test_recorded_takes_a_record_from_a_release_tag_run(self):
        # A pushed release tag's run has the tag's name as head_branch; its commit is on the default branch.
        good = "sha256:" + "1" * 64
        with tempfile.TemporaryDirectory() as tmp:
            r, out = self.recorded(Path(tmp), [self.artifact(14, good, branch="v1.2.0")])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((out / "backend").read_text(), f"{self.PREFIX}-backend@{good}\n")

    def test_recorded_takes_only_a_deploy_workflows_run(self):
        # A pull request's run executes its merge ref, whatever its head_sha: a PR whose head is a merged commit,
        # opened against another branch, runs that branch's workflow.
        good = "sha256:" + "1" * 64
        for run in (
            "pull_request .github/workflows/deploy.yml",
            "pull_request_target .github/workflows/deploy-production.yml",
            "push .github/workflows/ci.yml",
            None,  # the run could not be read: refuse
        ):
            with self.subTest(run=run), tempfile.TemporaryDirectory() as tmp:
                r, out = self.recorded(Path(tmp), [self.artifact(14, good, run=run)])
                self.assertNotEqual(r.returncode, 0)
                self.assertFalse((out / "backend").exists())
        for run in (
            "workflow_dispatch .github/workflows/deploy.yml",
            "workflow_run .github/workflows/deploy-main.yml",
            "push .github/workflows/deploy-main.yml",
            "push .github/workflows/release.yml",
        ):
            with self.subTest(run=run), tempfile.TemporaryDirectory() as tmp:
                r, out = self.recorded(Path(tmp), [self.artifact(14, good, run=run)])
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_recorded_says_when_it_cannot_read_the_records(self):
        # A failed listing (an API error, no `actions: read`) is not "never reached production": it says so.
        with tempfile.TemporaryDirectory() as tmp:
            r, out = self.recorded(Path(tmp), [self.artifact(14, DIGEST)], listing_fails=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("Could not read", r.stdout)
            self.assertNotIn("never reached production", r.stdout)
            self.assertFalse((out / "backend").exists())

    def test_recorded_reads_every_page(self):
        text = render(BACKEND)["scripts/deploy/images.sh"]
        self.assertIn("gh api --paginate", text)

    def test_recorded_refuses_without_a_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            r, out = self.recorded(Path(tmp), [self.artifact(11, DIGEST, branch="feature", sha="f" * 40)], runs={"f" * 40: "diverged"})
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("deploy.yml", r.stdout + r.stderr)
            self.assertFalse((out / "backend").exists())

    def test_recorded_refuses_a_commit_not_on_the_default_branch(self):
        # A tag named "main" can make a run's head_branch read "main" for code that was never merged.
        for status in ("behind", "diverged"):
            with tempfile.TemporaryDirectory() as tmp:
                r, out = self.recorded(Path(tmp), [self.artifact(11, DIGEST)], compare=status)
                self.assertNotEqual(r.returncode, 0, status)
                self.assertIn("not on main", r.stdout + r.stderr)
                self.assertFalse((out / "backend").exists())
        with tempfile.TemporaryDirectory() as tmp:
            r, out = self.recorded(Path(tmp), [self.artifact(11, DIGEST)], compare="identical")
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_an_unsigned_record_is_refused(self):
        # ADR 0053: a record made before signing, or by anything but production's build, says to deploy again.
        with tempfile.TemporaryDirectory() as tmp:
            r, out = self.recorded(Path(tmp), [self.artifact(14, DIGEST, mac=None)])
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("gh workflow run deploy.yml", r.stdout)
            self.assertFalse((out / "backend").exists())

    def test_a_forged_record_that_passes_every_run_check_is_refused(self):
        # PR #182's second security review: a branch run of a changed workflow, push event, deploy.yml path, its
        # commit later merged. Everything about the run checks out; only production's key could have signed it.
        with tempfile.TemporaryDirectory() as tmp:
            forged = self.artifact(14, "sha256:" + "6" * 64, run="push .github/workflows/deploy.yml", mac="other-key")
            r, out = self.recorded(Path(tmp), [forged])
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("::warning", r.stdout)
            self.assertFalse((out / "backend").exists())

    def test_a_bad_signature_is_skipped_for_an_older_good_record(self):
        good = "sha256:" + "1" * 64
        for mac in ("other-key", "other-digest", "empty", None):
            with self.subTest(mac=mac), tempfile.TemporaryDirectory() as tmp:
                arts = [
                    self.artifact(15, "sha256:" + "6" * 64, mac=mac, created="2026-12-20T00:00:00Z"),
                    self.artifact(14, good),
                ]
                r, out = self.recorded(Path(tmp), arts)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual((out / "backend").read_text(), f"{self.PREFIX}-backend@{good}\n")
                self.assertIn("::warning", r.stdout)

    def test_a_failed_download_is_skipped_with_its_own_warning(self):
        good = "sha256:" + "1" * 64
        with tempfile.TemporaryDirectory() as tmp:
            arts = [self.artifact(15, DIGEST, mac="download-fails", created="2026-12-20T00:00:00Z"), self.artifact(14, good)]
            r, out = self.recorded(Path(tmp), arts)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual((out / "backend").read_text(), f"{self.PREFIX}-backend@{good}\n")
            self.assertIn("Could not download artifact 15", r.stdout)
            self.assertNotIn("no valid production signature", r.stdout)

    def test_a_flood_of_forged_merged_records_refuses_with_the_redeploy_command(self):
        # ADR 0053 accepts this: 50 forged records from merged commits fill the window. Each is named, and the
        # fallback is given.
        with tempfile.TemporaryDirectory() as tmp:
            arts = [
                self.artifact(500 + i, "sha256:" + "6" * 64, mac="other-key", created=f"2026-12-20T00:{i // 60:02d}:{i % 60:02d}Z")
                for i in range(55)
            ]
            arts.append(self.artifact(14, "sha256:" + "1" * 64))
            r, out = self.recorded(Path(tmp), arts)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(r.stdout.count("title=Record refused"), 50)
            self.assertIn("gh workflow run deploy.yml -f environment=production", r.stdout)
            self.assertFalse((out / "backend").exists())

    def test_recorded_needs_the_key_before_any_lookup(self):
        for key in ("", "abc", "g" * 64):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as tmp:
                r, out = self.recorded(Path(tmp), [self.artifact(14, DIGEST)], key=key)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("IMAGE_RECORD_KEY", r.stdout)
                self.assertFalse((Path(tmp) / "gh.log").exists())

    def test_recorded_refuses_a_bad_commit_or_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            r, _ = self.recorded(Path(tmp), [self.artifact(11, "sha256:nope")])
            self.assertNotEqual(r.returncode, 0)
        with tempfile.TemporaryDirectory() as tmp:
            r, _ = self.recorded(Path(tmp), [], commit="abc")
            self.assertNotEqual(r.returncode, 0)


class SignedRecordWorkflowTest(unittest.TestCase):
    """ADR 0053: production's build signs each record with a key only the production environment holds."""

    CALLER_CASES = ({}, {"N4": "Merge to main deploys prod"}, {"N4": "Manual deploy from the pipeline"}, {"N7": "Date-based tags"})

    def run_record(self, environment, key, digest=DIGEST, openssl_fails=False):
        wf = yaml.safe_load(render(BACKEND)[".github/workflows/deploy.yml"])
        step = steps_named(wf["jobs"]["build"])["Record the digest"]
        with tempfile.TemporaryDirectory() as tmp:
            env = {
                **os.environ,
                "APP": "backend",
                "TAG": "t",
                "DIGEST": digest,
                "ENVIRONMENT": environment,
                "COMMIT": "c" * 40,
                "IMAGE_RECORD_KEY": key,
                "GITHUB_REPOSITORY_ID": REPO_ID,
                "RUNNER_TEMP": tmp,
                "GITHUB_STEP_SUMMARY": str(Path(tmp) / "summary"),
            }
            if openssl_fails:
                env = {**env, **fakes(Path(tmp) / "bin", openssl="exit 1\n")}
            r = subprocess.run(["bash", "-e", "-c", step["run"]], env=env, capture_output=True, text=True)
            mac = Path(tmp) / "image" / "backend.mac"
            return r, (mac.read_text() if mac.exists() else None), step

    def test_production_signs_its_record(self):
        r, mac, step = self.run_record("production", RECORD_KEY)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(mac, record_mac("c" * 40, "backend", DIGEST) + "\n")
        self.assertEqual(step["env"]["IMAGE_RECORD_KEY"], "${{ secrets.IMAGE_RECORD_KEY }}")
        self.assertEqual(step["env"]["COMMIT"], "${{ needs.config.outputs.sha }}")
        self.assertEqual(step["env"]["ENVIRONMENT"], "${{ inputs.environment }}")

    def test_production_without_a_valid_key_fails(self):
        # A caller that passes nothing gives an empty string, with no error from GitHub.
        for key in ("", "abc"):
            with self.subTest(key=key):
                r, mac, _ = self.run_record("production", key)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("IMAGE_RECORD_KEY", r.stdout)
                self.assertIsNone(mac)

    def test_a_failing_openssl_fails_the_record_step(self):
        # Review of PR #186: without pipefail, cut hid the failure and wrote an empty signature.
        r, mac, _ = self.run_record("production", RECORD_KEY, openssl_fails=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNone(mac)

    def test_other_environments_need_no_key(self):
        r, mac, _ = self.run_record("staging", "")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIsNone(mac)

    def test_the_signature_goes_in_the_same_artifact(self):
        wf = yaml.safe_load(render(BACKEND)[".github/workflows/deploy.yml"])
        upload = steps_named(wf["jobs"]["build"])["actions/upload-artifact"]
        self.assertIn("${{ runner.temp }}/image/${{ matrix.app }}.mac", upload["with"]["path"])
        self.assertIn("${{ runner.temp }}/image/${{ matrix.app }}\n", upload["with"]["path"] + "\n")
        secrets = wf[True]["workflow_call"]["secrets"]["IMAGE_RECORD_KEY"]  # YAML 1.1 reads the key `on` as True
        self.assertFalse(secrets["required"])  # staging-only callers pass none

    def test_callers_pass_the_key_by_name(self):
        seen = set()
        for answers in self.CALLER_CASES:
            files = render(BACKEND, **answers)
            for name in ("deploy-main.yml", "deploy-production.yml", "release.yml"):
                rel = f".github/workflows/{name}"
                if rel not in files:
                    continue
                for job_name, job in yaml.safe_load(files[rel])["jobs"].items():
                    if job.get("uses") != "./.github/workflows/deploy.yml":
                        continue
                    seen.add(name)
                    with self.subTest(workflow=name, job=job_name, **answers):
                        self.assertEqual(job.get("secrets"), {"IMAGE_RECORD_KEY": "${{ secrets.IMAGE_RECORD_KEY }}"})
        self.assertEqual(seen, {"deploy-main.yml", "deploy-production.yml", "release.yml"})

    def test_rollback_gives_the_key_to_recorded(self):
        for target, answers in TARGETS.items():
            with self.subTest(target=target):
                wf = yaml.safe_load(render(BACKEND, **answers)[".github/workflows/rollback.yml"])
                step = steps_named(wf["jobs"]["rollback"])["The images to put back"]
                self.assertEqual(step["env"]["IMAGE_RECORD_KEY"], "${{ secrets.IMAGE_RECORD_KEY }}")

    def test_the_rollback_runbook_explains_signed_records(self):
        runbook = render(BACKEND)["docs/runbooks/rollback.md"]
        self.assertIn("IMAGE_RECORD_KEY", runbook)
        self.assertIn("before records were signed", runbook)
        self.assertIn("key has been changed since", runbook)
        self.assertIn("set the key and deploy production once", runbook)

    def test_the_deploy_doc_sets_the_key_with_the_branch_rule(self):
        doc = render(BACKEND)["docs/deploy.md"]
        self.assertIn("never as a repository or organization secret", doc)
        self.assertIn("openssl rand -hex 32 | gh secret set IMAGE_RECORD_KEY --env production", doc)
        rule = doc.index("**Production runs only from the default branch**")
        self.assertLess(rule, doc.index("IMAGE_RECORD_KEY"))


class NotCreatedTest(unittest.TestCase):
    """#139: every answer that needs infrastructure is generated, or named in the README's "Not generated yet"."""

    # The answers the AWS starter builds (templates/infra/aws): the database, the secrets, the logs, the budget.
    GENERATED = {"D3", "F7", "F14", "F15"}

    @staticmethod
    def missing(readme: str, answers: dict, data: dict) -> list[str]:
        todo = readme.split("Not generated yet", 1)[1]
        out = []
        for qid, rule in data["not_created"].items():
            value = infra._value(answers, qid)
            if value and value not in rule.get("none", []) and ("only" not in rule or value in rule["only"]):
                if f"({qid} {value})" not in todo:
                    out.append(qid)
        return out

    def test_every_chosen_service_is_named(self):
        for f3 in (F3["ecs"], F3["ec2"]):
            with self.subTest(f3=f3):
                readme = render(INFRA_REPO, F3=f3)["README.md"]
                answers = confirmed_answers(profile(F3=f3))
                self.assertEqual(self.missing(readme, answers, INFRA), [])
                for qid in ("B5", "D5", "D8", "D10", "D12", "D13"):
                    self.assertIn(f"({qid} ", readme.split("Not generated yet", 1)[1])

    def test_every_service_question_is_generated_or_listed(self):
        """A question whose answer can name a cloud service must be in one of the two lists, or this fails."""
        services = {"B5", "D3", "D5", "D7", "D8", "D10", "D12", "D13", "F7", "F14", "F15"}
        self.assertEqual(services - set(INFRA["not_created"]) - self.GENERATED, set())

    def test_an_answer_in_neither_place_fails(self):
        answers = confirmed_answers(profile())
        readme = render(INFRA_REPO)["README.md"]
        self.assertEqual(self.missing(readme, answers, INFRA), [])
        self.assertEqual(self.missing(readme.replace("(D5 Redis / Valkey)", ""), answers, INFRA), ["D5"])


class DocsNameRealWorkflowsTest(unittest.TestCase):
    """#150: the generated docs name only workflows the repo has, so a runbook read in an incident works."""

    WORKFLOWS = {p.name.removesuffix(".tmpl") for p in (ROOT / "templates/common/.github/workflows").glob("*.yml.tmpl")}
    TITLES = {"Deploy main": "deploy-main.yml", "Deploy production": "deploy-production.yml", "Release": "release.yml"}
    CASES = (
        {},
        {"F11": "docker-compose for services only (DB, cache), apps run natively"},
        {"F11": "No Docker"},
        {"F2": "Vercel / Netlify + managed DB"},
        {"F2": "DigitalOcean"},
        {"N4": "Merge to main deploys prod"},
        {"N4": "Manual deploy from the pipeline"},
        {"N7": "Date-based tags"},
        {"N7": "None"},
        {"F3": F3["ec2"]},
        {"F3": F3["eks"]},
        {"F4": "dev + prod"},
    )

    def test_every_workflow_named_in_the_docs_is_in_the_repo(self):
        for answers in self.CASES:
            for repo in (BACKEND, WEB):
                files = render(repo, **answers)
                have = {rel.rsplit("/", 1)[1] for rel in files if rel.startswith(".github/workflows/")}
                for rel, text in files.items():
                    if not (rel.endswith(".md") and (rel.startswith("docs/") or rel == "README.md")):
                        continue
                    named = {n for n in re.findall(r"\b([a-z0-9-]+\.yml)\b", text) if n in self.WORKFLOWS}
                    named |= {wf for title, wf in self.TITLES.items() if f"**{title}**" in text}
                    with self.subTest(repo=repo["name"], file=rel, **answers):
                        self.assertEqual(named - have, set())

    def test_runbooks_without_a_deploy_workflow_say_what_to_write_first(self):
        files = render(BACKEND, F11="docker-compose for services only (DB, cache), apps run natively")
        self.assertNotIn(".github/workflows/deploy.yml", files)
        for rel in ("docs/runbooks/deploy.md", "docs/runbooks/rollback.md"):
            with self.subTest(file=rel):
                self.assertIn("TODO:", files[rel])
                self.assertNotIn("gh workflow run", files[rel])


if __name__ == "__main__":
    unittest.main()
