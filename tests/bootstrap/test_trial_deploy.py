"""Deploy-to-AWS and security bugs found by the #123 trial (#132-#140, #142, #151, #155, #160).

Each case renders the shipped templates for the fixture profile with some answers changed and checks the rendered
files. Some run the rendered scripts with fake `aws`, `docker`, `flock` and `sleep` commands on PATH, so nothing reaches
a cloud. With terraform on PATH, the server's boot script is rendered by Terraform's own `templatefile`. With
SEMGREP=1 and uvx on PATH, the generated infra repo is scanned with the command its CI runs (it fetches the rules).
"""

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

    def run_release(self, repo, tag, server: Path, log: Path, action="release", ok=True, fail_pull=False):
        script = render(repo, **EC2)["scripts/deploy/ec2.sh"]
        with tempfile.TemporaryDirectory() as tmp:
            sent = Path(tmp) / "sent.json"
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
                    "TAG": tag,
                    "ENVIRONMENT": "staging",
                    "AWS_REGION": "ap-south-1",
                },
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            remote = json.loads(sent.read_text())["commands"][0].replace("cd /opt/slotwise", f"cd {server}")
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
            (server / "release.env").write_text("REGISTRY=old\nWEB_TAG=w0\n")
            self.run_release(BACKEND, "b1", server, log)
            self.run_release(WEB, "w1", server, log)
            release = dict(line.split("=", 1) for line in (server / "release.env").read_text().split())
            self.assertEqual(release, {"REGISTRY": "1.dkr.ecr.ap-south-1.amazonaws.com", "BACKEND_TAG": "b1", "WEB_TAG": "w1"})
            before_b1 = next((server / "releases").glob("*-b1.env")).read_text()
            self.assertTrue(before_b1.startswith("# before backend=b1\n"), before_b1)
            self.assertIn("WEB_TAG=w0", before_b1)
            self.assertIn("BACKEND_TAG=b1", next((server / "releases").glob("*-w1.env")).read_text())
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
            (server / "release.env").write_text("REGISTRY=old\nBACKEND_TAG=b0\n")
            (server / "refresh-secrets.sh").write_text("#!/bin/bash\necho 'error: could not read' >&2\nexit 1\n")
            (server / "refresh-secrets.sh").chmod(0o700)
            self.run_release(BACKEND, "b1", server, log, ok=False)
            self.assertEqual((server / "release.env").read_text(), "REGISTRY=old\nBACKEND_TAG=b0\n")
            self.assertFalse((server / "releases").exists())
            self.assertFalse([c for c in log.read_text().splitlines() if " pull " in c or " up " in c])

    def test_a_failed_pull_leaves_the_release_as_it_was(self):
        with tempfile.TemporaryDirectory() as tmp:
            server, log = Path(tmp) / "server", Path(tmp) / "docker.log"
            server.mkdir()
            (server / "release.env").write_text("REGISTRY=old\nBACKEND_TAG=b0\n")
            self.run_release(BACKEND, "b1", server, log, ok=False, fail_pull=True)
            self.assertEqual((server / "release.env").read_text(), "REGISTRY=old\nBACKEND_TAG=b0\n")

    def test_server_compose_has_one_tag_per_app(self):
        user_data = render(INFRA_REPO, **EC2)["templates/ec2-user-data.sh.tftpl"]
        self.assertIn("$${${upper(app)}_TAG:-not-deployed-yet}", user_data)
        self.assertNotIn("IMAGE_TAG", user_data)

    def test_rollback_uses_the_release_step_and_names_its_apps(self):
        files = render(BACKEND, **EC2)
        self.assertIn("scripts/deploy/ec2.sh release", files[".github/workflows/rollback.yml"])
        self.assertIn("up -d --no-deps backend", files["docs/runbooks/rollback.md"])


class Ec2MetadataTest(unittest.TestCase):
    """2026-12-30 decision: the apps' containers cannot reach the instance metadata service, so they cannot use the
    server's role, which may read every app's secrets. Only the host (refresh-secrets.sh, the ECR login) uses it."""

    def test_containers_cannot_reach_the_metadata_service(self):
        compute = render(INFRA_REPO, **EC2)["compute-ec2-caddy.tf"]
        self.assertIn("http_put_response_hop_limit = 1", compute)
        self.assertNotIn("hop_limit = 2", compute)

    def test_no_file_claims_each_app_reads_only_its_secrets(self):
        files = render(INFRA_REPO, **EC2)
        for rel, text in files.items():
            with self.subTest(rel=rel):
                self.assertNotIn("reads only its own secrets", text)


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
        self.assertEqual(services["web"]["image"], "${REGISTRY}/slotwise-web:${WEB_TAG:-not-deployed-yet}")

    def test_first_boot_without_a_release_starts_caddy_only(self):
        self.assertIn("up -d caddy", self.boot)
        released = boot_script(self.tftpl, self.APPS, self.SECRETS, image_tag="abc")
        self.assertIn("printf '%s_TAG=%s\\n' 'BACKEND' 'abc'", released)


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
