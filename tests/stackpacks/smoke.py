#!/usr/bin/env python3
"""Smoke test one stack pack for real: generate, install, run the first test and the checks the generated CI runs
(lint, format check, type check, build), start it, call the health route.

    uv run --no-project --with pyyaml python3 tests/stackpacks/smoke.py <pack-id> [--docker-build] [--scan]

--docker-build also builds the image of the generated Dockerfile, right after generation, as a fresh checkout would
(the CI workflow passes it; it needs Docker). For a template pack it then runs the image, waits for its HEALTHCHECK
to report healthy and checks that `docker stop` ends it within 10 seconds. The rails pack needs Docker with or
without the flag, for its Postgres container.

A pack with an `e2e` command gets its browser installed and its E2E smoke run, as `e2e.yml` does. --scan also runs
the security job's scanners on the generated repo (ADR 0010): OSV-Scanner (the binary named by $OSV_SCANNER, or
`osv-scanner` on PATH), Semgrep through uvx, and govulncheck for a Go pack.

It needs the network and the pack's toolchain, and runs the pack's generator (third-party code; a template pack has
none, generate.py writes its starter), so tests/run.sh
does not run it: .github/workflows/stack-packs.yml does. Everything happens in a temp folder that is removed at the
end. Exits 1 at the first step that fails, naming it.
"""

from __future__ import annotations

import contextlib
import copy
import http.client
import json
import os
import shlex
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "bootstrap" / "scripts"
FIXTURE = ROOT / "tests" / "bootstrap" / "fixtures" / "profile-approved.yaml"
sys.path.insert(0, str(SCRIPTS))

import yaml  # noqa: E402
from conditions import evaluate, parse  # noqa: E402
from generate import STACK_QUESTION, load_stack_packs  # noqa: E402
from packs import command, load_coverage_targets, pack_for  # noqa: E402
from questionnaire import answer_fits, load_questions, offered_options  # noqa: E402

STEP_TIMEOUT = 600  # below the workflow job's timeout, so a hung step is named here
HEALTH_TIMEOUT = 60
GRACE = 5
POSTGRES_IMAGE = "postgres:18-alpine"  # the image of the generated CI's Postgres service
DB_TIMEOUT = 60
HEALTHY_TIMEOUT = 90  # Docker runs the first HEALTHCHECK one interval (30 s by default) after the start
DOCKER_STOP_LIMIT = 10
# The versions the generated security job pins (templates/common/.github/workflows/ci.yml.tmpl); a test keeps them equal.
GOVULNCHECK = "golang.org/x/vuln/cmd/govulncheck@v1.11.0"
# Settings an app needs to start that a person gets from a vendor account: stand-ins for the health step. The Shopify
# app's keys come from the Shopify CLI or `shopify app env pull` (.env), which need a Partner login.
APP_ENV = {
    "shopify-app": {
        "SHOPIFY_API_KEY": "smoke-api-key",
        "SHOPIFY_API_SECRET": "smoke-api-secret",
        "SHOPIFY_APP_URL": "http://localhost:3000",
        "SCOPES": "write_products",
    },
}


class Failed(Exception):
    pass


def say(text: str) -> None:
    print(f"smoke: {text}", file=sys.stderr, flush=True)


def group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:  # macOS: only zombies are left
        return False
    return True


def stop(proc: subprocess.Popen) -> None:
    """End the command and everything it started: SIGTERM to its process group, SIGKILL after a few seconds."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, sig)
        deadline = time.monotonic() + GRACE
        while time.monotonic() < deadline:
            proc.poll()  # reap the leader, or the group never looks empty
            if not group_alive(proc.pid):
                proc.wait()
                return
            time.sleep(0.1)
    proc.wait()


def start(argv: list[str], cwd: Path, env: dict) -> subprocess.Popen:
    try:
        return subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=sys.stderr, start_new_session=True)
    except OSError as e:
        raise Failed(f"`{shlex.join(argv)}` could not start: {e}") from e


def run(step: str, argv: list[str], cwd: Path, env: dict) -> None:
    say(f"step {step}: {shlex.join(argv)}")
    began = time.monotonic()
    proc = start(argv, cwd, env)
    try:
        proc.wait(timeout=STEP_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise Failed(f"did not finish within {STEP_TIMEOUT} seconds") from e
    finally:
        stop(proc)
    if proc.returncode != 0:
        raise Failed(f"exit code {proc.returncode}")
    say(f"step {step}: ok ({time.monotonic() - began:.0f}s)")


def port_free(port: int) -> bool:
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with socket.socket(family) as s:
            s.settimeout(1)
            if s.connect_ex((host, port)) == 0:
                return False
    # Bind loopback for an instant: a server that holds the port but did not answer connect_ex. Loopback only (#31):
    # the servers this test starts listen there, and a connect to loopback also reaches one on every interface.
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # a closed connection in TIME_WAIT is not a server
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def pick_port(wanted: int) -> int:
    """The pack's health port, or a free one when something on this machine already listens there."""
    if port_free(wanted):
        return wanted
    port = free_port()
    say(f"port {wanted} is busy on this machine; using {port}")
    return port


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def status_of(port: int, path: str) -> int | None:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)  # no proxy, whatever the environment says
    try:
        conn.request("GET", path)
        return conn.getresponse().status
    except (OSError, http.client.HTTPException):
        return None
    finally:
        conn.close()


def check_health(pack: dict, repo: Path, env: dict) -> None:
    path = pack["health"]["path"]
    port = pick_port(pack["health"]["port"])
    argv = pack["commands"]["dev"]
    if port != pack["health"]["port"]:  # not every dev server reads PORT
        argv = [*argv, *(arg.replace("{port}", str(port)) for arg in pack["health"].get("port_arg", []))]
    say(f"step health: PORT={port} {shlex.join(argv)}, then GET http://127.0.0.1:{port}{path}")
    began = time.monotonic()
    proc = start(argv, repo, {**env, "PORT": str(port), "SERVER_PORT": str(port)})  # Node reads PORT, Spring SERVER_PORT
    try:
        status = None
        while time.monotonic() - began < HEALTH_TIMEOUT:
            status = status_of(port, path)
            if status == 200:
                break
            if proc.poll() is not None:
                raise Failed(f"the dev server exited with code {proc.returncode} before answering")
            time.sleep(0.5)
        if status != 200:
            raise Failed(f"no 200 from port {port} within {HEALTH_TIMEOUT} seconds (last status: {status})")
        say(f"step health: 200 after {time.monotonic() - began:.0f}s")
    finally:
        stop(proc)
    if not port_free(port):
        raise Failed(f"something still listens on port {port} after the dev server was stopped")
    say("step health: ok, server stopped")


def profile_for(pack: dict) -> dict:
    """The approved test profile, cut to one repo whose stack is the pack's."""
    stack = pack["matches"][0]
    options = {q["id"]: q.get("options", []) for q in load_questions(ROOT / "data" / "questionnaire.yaml")}
    kind = next(k for k in ("backend", "web", "mobile") if stack in options[STACK_QUESTION[k]])
    profile = copy.deepcopy(yaml.safe_load(FIXTURE.read_text(encoding="utf-8")))
    qs = load_questions(ROOT / "data" / "questionnaire.yaml")
    by_id = {q["id"]: q for q in qs}
    answers = profile["answers"]
    # The stack only fits its own language (option_if, ADR 0014): set the earlier answer its condition names.
    cond = (by_id[STACK_QUESTION[kind]].get("option_if") or {}).get(stack, "")
    if cond.startswith("D1 = "):
        answers["D1"] = {"value": cond[len("D1 = ") :].split(" or ")[0], "source": "user"}
    # A pack that shares its stack with another is picked by its `when` (packs.pack_for): answer its first alternative.
    for qid, op, value in parse(pack["when"])[0] if "when" in pack else []:
        if op == "=":
            multi = by_id[qid].get("type") == "multi"  # A12 = Shopify app: a multi-choice answer is a list
            answers[qid] = {"value": [value] if multi else value, "source": "user"}
    answers[STACK_QUESTION[kind]] = {"value": stack, "source": "user"}
    # Answers that no longer fit the new language (an ORM, a test tool): take the first option that does. Questions
    # the new answers open (P1 once A12 includes Shopify app) get their first option too.
    for q in qs:
        asked = q["id"] not in answers and q.get("options") and evaluate(q.get("ask_if", "always"), answers)
        if asked or (q["id"] in answers and not answer_fits(q, answers[q["id"]], answers, by_id)):
            first = offered_options(q, answers, by_id)[0]
            answers[q["id"]] = {"value": [first] if q.get("type") == "multi" else first, "source": "user"}
    name = f"smoke-{pack['id']}"
    profile["repos"] = [{"name": name, "kind": kind, "stack": stack, "path": name}]
    if pack_for(stack, load_stack_packs(ROOT), answers)["id"] != pack["id"]:
        raise SystemExit(f"smoke: the test profile does not pick the {pack['id']} pack")
    return profile


def check_commands(pack: dict, repo: Path, env: dict) -> None:
    """Install, test, then what the generated CI runs, the way it runs it (templates/common/.github/workflows/ci.yml.tmpl)."""
    env = {**env, "CI": "true"}  # as on a runner: pnpm installs from the lockfile as it is
    commands = pack["commands"]
    locked = ["--locked"] if pack["toolchain"]["name"] == "python-uv" else []
    run("install", [*commands["install"], *locked], repo, env)
    run("test", commands["test"], repo, env)
    check_coverage(pack, repo, env)
    if command(pack, "lint"):
        run("lint", commands["lint"], repo, env)
    if command(pack, "format"):
        run("baseline", ["git", "init", "--quiet"], repo, env)
        run("baseline", ["git", "add", "--all"], repo, env)
        run("format", commands["format"], repo, env)
        run("format-check", ["git", "diff", "--exit-code"], repo, env)
    for step in ("typecheck", "build"):
        if command(pack, step):
            run(step, commands[step], repo, env)
    if command(pack, "e2e"):
        deps = ["--with-deps"] if sys.platform.startswith("linux") and env.get("GITHUB_ACTIONS") else []
        run("e2e-browser", ["pnpm", "exec", "playwright", "install", *deps, "--only-shell", "chromium"], repo, env)
        run("e2e", commands["e2e"], repo, env)


def check_coverage(pack: dict, repo: Path, env: dict) -> None:
    """The coverage gate (#54) as CI runs it, then the whole app against the highest target any answer can set:
    a freshly generated repo must pass whatever the team chose."""
    if not pack.get("coverage"):
        return
    if not (repo / ".buildstrata" / "coverage.json").is_file():
        raise Failed("the pack measures coverage, but the repo has no .buildstrata/coverage.json (the test profile asks for a target)")
    gate = [sys.executable, "-I", "scripts/check-coverage.py"]
    run("coverage", pack["coverage"]["run"], repo, env)
    run("coverage-gate", gate, repo, env)
    targets = load_coverage_targets()
    kind = json.loads((repo / ".buildstrata" / "coverage.json").read_text(encoding="utf-8"))["question"]
    highest = max(t["min"] for t in targets["targets"][kind].values() if t["scope"] == "all")
    run("coverage-gate-all", [*gate, "--scope", "all", "--min", str(highest)], repo, env)


def scan(pack: dict, repo: Path, env: dict) -> None:
    """The generated security job's scanners, with its flags. They run after install and build, so the tree is put
    in git first: Semgrep then scans only what a CI checkout has, and OSV-Scanner skips what .gitignore lists."""
    if not (repo / ".git").exists():
        run("baseline", ["git", "init", "--quiet"], repo, env)
    run("baseline", ["git", "add", "--all"], repo, env)
    osv = env.get("OSV_SCANNER", "osv-scanner")
    run("dependency-scan", [osv, "scan", "source", "--allow-no-lockfiles", "-r", "."], repo, env)
    if pack["toolchain"]["name"] == "go":
        run("govulncheck", ["go", "run", GOVULNCHECK, "./..."], repo, env)
    run("sast", sast_command(repo), repo, env)


def sast_command(repo: Path) -> list[str]:
    """The SAST step of the generated CI, run as it is there: its flags differ by pack."""
    workflow = yaml.safe_load((repo / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    steps = [s for s in workflow["jobs"]["security"]["steps"] if s.get("name") == "SAST"]
    if len(steps) != 1:
        raise SystemExit("smoke: the generated CI has no single SAST step (the test profile picks SAST in G3)")
    return shlex.split(steps[0]["run"])


@contextlib.contextmanager
def database(pack: dict, work: Path, env: dict):
    """The environment the app runs in: for Rails and Spring Boot (Java or Kotlin), pointed at a Postgres container
    that lives as long as this block (Spring's own tests use Testcontainers; its health step needs a database)."""
    if pack["id"] not in ("rails", "spring-boot", "spring-boot-kotlin"):
        yield {**env, **APP_ENV.get(pack["id"], {})}
        return
    name = f"smoke-postgres-{os.getpid()}"
    port = free_port()
    try:
        run(
            "database",
            [
                "docker",
                "run",
                "--rm",
                "-d",
                "--name",
                name,
                "-p",
                f"127.0.0.1:{port}:5432",
                "-e",
                "POSTGRES_PASSWORD=postgres",
                POSTGRES_IMAGE,
            ],
            work,
            env,
        )
        # -h: the server that initialises the database listens on the socket only, so TCP answers when it is done.
        ready = ["docker", "exec", name, "pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres"]
        deadline = time.monotonic() + DB_TIMEOUT
        while subprocess.run(ready, env=env, capture_output=True, timeout=DB_TIMEOUT).returncode != 0:
            if time.monotonic() > deadline:
                raise Failed(f"Postgres was not ready within {DB_TIMEOUT} seconds")
            time.sleep(0.5)
        yield {
            **env,
            "DATABASE_URL": f"postgres://postgres:postgres@127.0.0.1:{port}/postgres",
            "SPRING_DATASOURCE_URL": f"jdbc:postgresql://127.0.0.1:{port}/postgres",
            "SPRING_DATASOURCE_USERNAME": "postgres",
            "SPRING_DATASOURCE_PASSWORD": "postgres",
        }
    finally:
        subprocess.run(["docker", "stop", name], env=env, capture_output=True, timeout=DB_TIMEOUT, check=False)


def check_image(pack: dict, image: str, work: Path, env: dict) -> None:
    """Run the built image, wait for its HEALTHCHECK to pass, then time `docker stop`."""
    name = f"smoke-{pack['id']}-{os.getpid()}"

    def docker(*args: str) -> str:
        argv = ["docker", *args]
        try:
            done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=DB_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Failed(f"`{shlex.join(argv)}` did not run: {e}") from e
        if done.returncode != 0:
            raise Failed(f"`{shlex.join(argv)}` exited with code {done.returncode}: {done.stderr.strip()}")
        return done.stdout.strip()

    try:
        run("docker-run", ["docker", "run", "-d", "--name", name, image], work, env)
        began = time.monotonic()
        while True:
            running, health = docker("inspect", "-f", "{{.State.Running}} {{.State.Health.Status}}", name).split()
            if health == "healthy":
                break
            if running != "true" or health == "unhealthy" or time.monotonic() - began > HEALTHY_TIMEOUT:
                subprocess.run(["docker", "logs", name], env=env, stdout=sys.stderr, timeout=DB_TIMEOUT, check=False)
                raise Failed(f"the container did not turn healthy (running: {running}, health: {health})")
            time.sleep(1)
        say(f"step docker-healthy: healthy after {time.monotonic() - began:.0f}s")
        began = time.monotonic()
        docker("stop", "-t", str(DOCKER_STOP_LIMIT), name)  # explicit: the daemon's default can be shorter
        took = time.monotonic() - began
        code = docker("inspect", "-f", "{{.State.ExitCode}}", name)
        if took > DOCKER_STOP_LIMIT:
            raise Failed(f"docker stop took {took:.1f}s (exit code {code}): the app did not end on SIGTERM")
        say(f"step docker-stop: ok ({took:.1f}s, exit code {code})")
    finally:
        subprocess.run(["docker", "rm", "-f", name], env=env, capture_output=True, timeout=DB_TIMEOUT, check=False)


def smoke(pack: dict, work: Path, docker_build: bool = False, security: bool = False) -> None:
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}  # the app gets its own .venv
    profile = profile_for(pack)
    name = profile["repos"][0]["name"]
    profile_path = work / "project-profile.yaml"
    profile_path.write_text(yaml.safe_dump(profile, sort_keys=False, allow_unicode=True), encoding="utf-8")
    args = ["--profile", str(profile_path), "--out", str(work)]
    repo = work / name

    run("generate", [sys.executable, str(SCRIPTS / "generate.py"), *args], work, env)
    template = pack["create"]["kind"] == "template"  # generate.py wrote the starter: there is no generator to run
    if not template:
        run("create", [sys.executable, str(SCRIPTS / "stackpack.py"), "run", *args, "--repo", name, "--yes"], work, env)
        if not (repo / ".buildstrata" / "stack.json").is_file():
            raise Failed("stackpack.py wrote no .buildstrata/stack.json, so no generator ran")
    if docker_build and (pack.folder / "files" / "Dockerfile.tmpl").is_file():
        if not (repo / "Dockerfile").is_file():
            raise Failed("the pack ships a Dockerfile but the repo has none")
        image_id = work / "image-id"
        run("docker-build", ["docker", "build", "--iidfile", str(image_id), "."], repo, env)
        if template:
            check_image(pack, image_id.read_text(encoding="utf-8").strip(), work, env)
    for step in ("install", "test"):
        if not command(pack, step):
            raise Failed(f"the pack sets no {step} command")
    with database(pack, work, env) as app_env:
        check_commands(pack, repo, app_env)
        if security:
            scan(pack, repo, app_env)
        if not command(pack, "dev"):
            raise Failed("the pack sets no dev command")
        if pack.get("health"):  # a mobile app is not a server: its dev command needs a device
            check_health(pack, repo, app_env)


def main(argv: list[str]) -> int:
    packs = load_stack_packs(ROOT)
    docker_build = "--docker-build" in argv
    security = "--scan" in argv
    argv = [a for a in argv if a not in ("--docker-build", "--scan")]
    if len(argv) != 1 or argv[0] not in packs:
        print(f"usage: smoke.py <pack-id> [--docker-build] [--scan], pack-id one of: {', '.join(packs)}", file=sys.stderr)
        return 2
    pack = packs[argv[0]]
    signal.signal(signal.SIGTERM, lambda signum, _frame: sys.exit(128 + signum))  # end through the clean-up
    with tempfile.TemporaryDirectory(prefix=f"smoke-{argv[0]}-", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp).resolve()
        say(f"pack {argv[0]} in {work}")
        try:
            smoke(pack, work, docker_build, security)
        except Failed as e:
            say(f"FAILED {argv[0]}: {e} (see the last step above)")
            return 1
    say(f"PASSED {argv[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
