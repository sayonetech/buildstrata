"""The Terraform / OpenTofu starter (ADR 0025, docs/research/2026-12-27-infra-starter.md).

When F1 is Terraform or OpenTofu and F2 is AWS, GCP or Azure, the repo that holds the infrastructure gets a starter
it can plan on the first day: one root module, one `.tfvars` and one backend file per F4 environment, a `bootstrap/`
root for the state bucket and the GitHub OIDC roles, `.github/workflows/infra.yml`, and Makefile targets.

- Where: the root of a `kind: infra` repo; `infra/` of the apps repo of a single-repo monorepo (no infra repo).
- What: `templates/infra/<cloud>/**` and `templates/infra/root/**` into the Terraform root; `compute-<id>.tf` only for
  the F3 choice; `env/ENV.*` once per environment. The pins and maps come from `data/infra.yaml` as `pack.tf_*` values.
- Anything else (another F1 or F2 in the repo that would hold it): no Terraform, a README TODO naming the answer.

`plan` returns the files, the `pack.*` values the shared templates see (Makefile targets and setup line, README
section) and the values data/repo-tools.yaml's `answers` are evaluated with (`pack.tf_engine`, `pack.tf_infra_repo`),
so mise.toml and scripts/check-tools.sh pin the engine, TFLint and Trivy.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from conditions import evaluate
from questionnaire import confirmed_answers
from render import render

DATA = Path(__file__).resolve().parents[3] / "data" / "infra.yaml"
CLOUDS = {"AWS": "aws", "GCP": "gcp", "Azure": "azure"}
BACKENDS = {"aws": "s3", "gcp": "gcs", "azure": "azurerm"}
DR_OPTION = "30-day point-in-time restore"  # K4's second option, compared as a prefix
BUDGET_OPTION = "Monthly budget"  # F15's first option
LOGS_OPTION = "CloudWatch Logs"  # F14's first option
SECRETS = {"aws": "AWS Secrets Manager", "gcp": "GCP Secret Manager", "azure": "Azure Key Vault"}  # F7, per cloud
WORKFLOW = ".github/workflows/infra.yml"
RUNBOOK = "docs/runbooks/restore.md"
# Makefile targets, in `make help` order: (name, help text, recipe lines). `{n}` is the prefix (`tf-` in a monorepo).
TARGETS = (
    (
        "init",
        "Point {tool} at ENV's state (make {n}init ENV=staging; ENV is dev by default)",
        ("$(TF) -chdir=$(TF_DIR) init -input=false -reconfigure -backend-config=$(TF_BACKEND)",),
    ),
    (
        "plan",
        "Plan ENV's changes into $(TF_DIR)/ENV.tfplan for review",
        ("$(TF) -chdir=$(TF_DIR) plan -input=false -var-file=$(TF_VARS) -out=$(ENV).tfplan",),
    ),
    (
        "apply",
        "Apply the plan that make {n}plan wrote, nothing else",
        (
            '@test -f $(TF_DIR)/$(ENV).tfplan || { echo "No $(TF_DIR)/$(ENV).tfplan: run make {n}plan ENV=$(ENV) first and read it."; exit 1; }',  # noqa: E501  (one recipe or sentence line)
            "$(TF) -chdir=$(TF_DIR) apply -input=false $(ENV).tfplan",
        ),
    ),
    (
        "destroy",
        "Destroy ENV's resources (refuses production)",
        (
            '@[ "$(ENV)" != "production" ] || { echo "Refusing to destroy production. Do it in the console with a second person, after a backup."; exit 1; }',  # noqa: E501  (one recipe or sentence line)
            "$(TF) -chdir=$(TF_DIR) destroy -var-file=$(TF_VARS)",
        ),
    ),
    ("fmt", "Format the .tf files", ("$(TF) -chdir=$(TF_DIR) fmt -recursive",)),
    (
        "validate",
        "Check the configuration without touching the cloud",
        (
            "$(TF) -chdir=$(TF_DIR) init -backend=false -input=false",
            "$(TF) -chdir=$(TF_DIR) validate",
            "$(TF) -chdir=$(TF_DIR)/bootstrap init -backend=false -input=false",
            "$(TF) -chdir=$(TF_DIR)/bootstrap validate",
        ),
    ),
    (
        "lint",
        "Lint with TFLint",
        ('cd $(TF_DIR) && tflint --init --config="$$PWD/.tflint.hcl" && tflint --recursive --config="$$PWD/.tflint.hcl"',),
    ),
    (
        "scan",
        "Scan for misconfigurations with Trivy (HIGH and CRITICAL)",
        ("trivy config --severity HIGH,CRITICAL --exit-code 1 $(TF_DIR)",),
    ),
    (
        "lock",
        "Lock the providers (both roots) for Linux CI and both kinds of Mac; commit the two lock files",
        (
            # providers lock reads the modules' providers too, so they must be installed first (no backend needed)
            "$(TF) -chdir=$(TF_DIR) init -backend=false -input=false",
            "$(TF) -chdir=$(TF_DIR)/bootstrap init -backend=false -input=false",
            "$(TF) -chdir=$(TF_DIR) providers lock -platform=linux_amd64 -platform=darwin_arm64 -platform=darwin_amd64",
            "$(TF) -chdir=$(TF_DIR)/bootstrap providers lock -platform=linux_amd64 -platform=darwin_arm64 -platform=darwin_amd64",
        ),
    ),
    ("check", "Format, validate, lint and scan, as CI does", ()),
    (
        "bootstrap",
        "Once, by an admin: create the state bucket and the CI roles (local state)",
        (
            "$(TF) -chdir=$(TF_DIR)/bootstrap init -input=false",
            "$(TF) -chdir=$(TF_DIR)/bootstrap apply -var-file=bootstrap.tfvars",
        ),
    ),
    (
        "bootstrap-migrate",
        "Once, after bootstrap: move its state into the bucket it made",
        (
            "@printf '%s\\n' '# Written by make {n}bootstrap-migrate: the bootstrap state lives in the bucket it created.' 'terraform {' '  backend \"$(TF_BACKEND_TYPE)\" {}' '}' > $(TF_DIR)/bootstrap/backend.tf",  # noqa: E501  (one recipe or sentence line)
            "$(TF) -chdir=$(TF_DIR)/bootstrap init -migrate-state -backend-config=../env/bootstrap.$(TF_BACKEND_TYPE).tfbackend",
        ),
    ),
)
NEEDS_ENV = {"init", "plan", "apply", "destroy"}


def load(path: Path = DATA) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def server_env(apps: dict, app_packs: dict, answers: dict, data: dict | None = None) -> dict[str, dict[str, str]]:
    """The settings each app gets on the EC2 server (data/infra.yaml `server_env`, #138): app -> {NAME: value}.
    `apps` are the apps the deploy workflows deploy (name -> port, health_path), `app_packs` their stack pack ids."""
    data = data or load()
    fields = {"backend_port": str(apps["backend"]["port"])} if "backend" in apps else {}
    out: dict[str, dict[str, str]] = {}
    for rule in data["server_env"]:
        kind = rule["kind"]
        if kind not in apps or ("packs" in rule and app_packs.get(kind) not in rule["packs"]):
            continue
        if "when" in rule and not evaluate(rule["when"], answers):
            continue
        for name, value in rule["vars"].items():
            needs = re.findall(r"\{([a-z_]+)\}", str(value))
            if all(f in fields for f in needs):
                out.setdefault(kind, {})[name] = re.sub(r"\{([a-z_]+)\}", lambda m: fields[m.group(1)], str(value))
    return out


def not_created(answers: dict, data: dict | None = None) -> list[str]:
    """The README's TODO lines for each chosen service the starter does not create (data/infra.yaml, #139)."""
    data = data or load()
    lines = []
    for qid, rule in data["not_created"].items():
        value = _value(answers, qid)
        if not value or value in rule.get("none", []) or ("only" in rule and value not in rule["only"]):
            continue
        named = f"{rule['what']} ({qid} {_typed(answers, qid)})"
        lines.append(f"- TODO: not created here: {named}. Add it by hand, or record in an ADR why it is not needed.")
    return lines


def target(repo: dict, profile: dict) -> str | None:
    """Where this repo holds the infrastructure: "" (an infra repo's root), "infra/" (the apps repo of a monorepo
    with no infra repo), or None."""
    if repo.get("kind") == "infra":
        return ""
    if repo.get("kind") == "apps" and not any(isinstance(r, dict) and r.get("kind") == "infra" for r in profile.get("repos") or []):
        return "infra/"
    return None


def unserved(profile: dict) -> str | None:
    """Why the Terraform starter does not serve this project's infrastructure ("F1 = Pulumi"), or None: it does, or
    there is no infrastructure code to write (nothing answered, or "Manual (console)")."""
    answers = confirmed_answers(profile)
    f1, f2 = _value(answers, "F1"), _value(answers, "F2")
    if not f1 or f1.startswith("Manual"):
        return None
    if f1 not in load()["engines"]:
        return f"F1 = {_typed(answers, 'F1')}"
    return None if f2 in CLOUDS else f"F2 = {_typed(answers, 'F2')}"


def _typed(answers: dict, qid: str) -> str:
    """The answer as the person gave it: what they typed for "Other"."""
    value = _value(answers, qid)
    return str(answers[qid].get("other") or value) if value == "Other" else value


def _value(answers: dict, qid: str) -> str:
    v = (answers.get(qid) or {}).get("value")
    return str(v[0] if isinstance(v, list) and v else v or "")


def value_names(data: dict | None = None) -> set[str]:
    """Every `pack.*` name this module can give a template (scripts/check.py's known placeholders)."""
    data = data or load()
    names = {
        "engine",
        "bin",
        "version",
        "required",
        "cloud",
        "compute",
        "paas",
        "compute_todo",
        "db",
        "db_version",
        "db_family",
        "db_port",
        "db_gcp",
        "db_azure",
        "db_todo",
        "region",
        "backup_region",
        "dr",
        "backup_days",
        "logs",
        "logs_todo",
        "budget",
        "secrets",
        "secrets_todo",
        "envs",
        "env_list",
        "env",
        "env_size",
        "dir",
        "monorepo",
        "infra_repo",
        "backend",
        "repo",
        "slug_short",
        "tflint",
        "trivy",
        "health_path",
        "port",
        "multi_region",
        "preview",
        "engine_mise",
        "action",
        "action_tag",
        "action_sha",
        "version_input",
        "wrapper_input",
        "apply_envs",
        "apply_env_list",
        "prod",
        "caddy",
        "compose",
        "apps",
        "app_list",
        "apps_hcl",
        "secret_names_hcl",
        "services_todo",
    }
    names |= {f"p_{k}" for k in data["providers"]} | {f"m_{k}" for k in data["modules"]}
    names |= {f"r_{k}" for k in data["tflint"]["rulesets"]} | {f"a_{k}" for k in data["actions"]} | {f"t_{k}" for k in data["actions"]}
    return {f"pack.tf_{n}" for n in names} | {f"pack.infra_{n}" for n in ("section", "make", "phony", "todo", "setup")}


def values(repo: dict, profile: dict, data: dict, prefix: str, apps: dict | None = None) -> dict[str, str] | None:
    """The `pack.tf_*` values of the starter, or None when the answers give no Terraform starter. `apps` are the
    apps the deploy workflows deploy (name -> port, health_path); a backend on the default port when none is known."""
    answers = confirmed_answers(profile)
    engine = data["engines"].get(_value(answers, "F1"))
    cloud = CLOUDS.get(_value(answers, "F2"))
    if not engine or not cloud:
        return None
    slug = str((profile.get("project") or {}).get("slug") or "app")
    region_key = _value(answers, "F9") if _value(answers, "F9") in data["regions"] else "US"
    primary, backup = data["regions"][region_key][cloud]
    envs = data["environments"].get(_value(answers, "F4"), ["dev", "staging", "production"])
    f3 = _value(answers, "F3")
    compute = {"aws": data["compute"].get(f3, "ec2-caddy"), "gcp": "cloud-run", "azure": "container-apps"}[cloud]
    db = data["databases"].get(_value(answers, "D3"))
    name = str(repo.get("name") or slug)
    v = {
        "engine": engine["id"],
        "bin": engine["binary"],
        "version": str(engine["version"]),
        "engine_mise": engine["mise"],
        "action": engine["action"],
        "action_tag": engine["action_tag"],
        "action_sha": engine["action_sha"],
        "version_input": engine["version_input"],
        "wrapper_input": engine["wrapper_input"],
        "required": data["required_version"],
        "cloud": cloud,
        "compute": compute,
        "region": primary,
        "backup_region": backup,
        "backup_days": "30" if _value(answers, "K4").startswith(DR_OPTION) else "7",
        "envs": " ".join(envs),
        "env_list": ", ".join(f'"{e}"' for e in envs),
        "apply_envs": " ".join(e for e in envs if e != "production"),
        "apply_env_list": ", ".join(f'"{e}"' for e in envs if e != "production"),
        "dir": prefix.rstrip("/") or ".",
        "backend": BACKENDS[cloud],
        "repo": name if re.fullmatch(r"[A-Za-z0-9._-]+", name) else slug,
        "slug_short": slug.replace("-", "")[:14],
        "tflint": str(data["tflint"]["version"]),
        "trivy": str(data["trivy"]["version"]),
        "health_path": data["app"]["health_path"],
        "port": str(data["app"]["port"]),
        "caddy": data["app"]["caddy_image"],
        "compose": str(data["app"]["compose_version"]),
    }
    apps = apps or {"backend": {"port": data["app"]["port"], "health_path": data["app"]["health_path"]}}
    v["apps"] = " ".join(apps)
    v["app_list"] = ", ".join(f'"{a}"' for a in apps)
    width = max(len(a) for a in apps)

    def env_hcl(c: dict) -> str:
        # the server's settings for the app (EC2 only: the Compose file reads them; #138)
        env = (c.get("env") or {}) if compute == "ec2-caddy" else {}
        return (", env = { " + ", ".join(f'{k} = "{x}"' for k, x in env.items()) + " }") if env else ""

    v["apps_hcl"] = "\n".join(
        f'    {a:<{width}} = {{ port = {int(c["port"])}, health_path = "{c["health_path"]}"{env_hcl(c)} }}' for a, c in apps.items()
    )
    # each app's own secrets (#138): a backend starts with one, a web app with none
    first = {a: '"APP_SECRET_KEY"' if a == "backend" else "" for a in apps}
    v["secret_names_hcl"] = "\n".join(f"    {a:<{width}} = [{names}]" for a, names in first.items())
    if todo := not_created(answers, data):
        v["services_todo"] = "\n".join(todo)
    v |= {f"p_{k}": str(x) for k, x in data["providers"].items()}
    v |= {f"m_{k}": str(x) for k, x in data["modules"].items()}
    v |= {f"r_{k}": str(x) for k, x in data["tflint"]["rulesets"].items()}
    v |= {f"a_{k}": f"{a['repo']}@{a['sha']}" for k, a in data["actions"].items()} | {
        f"t_{k}": a["tag"] for k, a in data["actions"].items()
    }
    flags = {
        "monorepo": prefix != "",
        "infra_repo": prefix == "",
        "prod": "production" in envs,
        "paas": cloud == "aws" and f3.startswith("PaaS"),
        "compute_todo": cloud != "aws"
        and f3 not in ("", "Containers (ECS Fargate / Cloud Run / ACA)")
        or (cloud == "aws" and f3 not in data["compute"]),
        "dr": _value(answers, "K4").startswith(DR_OPTION),
        "logs": cloud == "aws" and _value(answers, "F14").startswith(LOGS_OPTION),
        "logs_todo": bool(_value(answers, "F14")) and not (cloud == "aws" and _value(answers, "F14").startswith(LOGS_OPTION)),
        "budget": _value(answers, "F15").startswith(BUDGET_OPTION),
        "secrets": _value(answers, "F7") == SECRETS[cloud],
        "secrets_todo": bool(_value(answers, "F7")) and _value(answers, "F7") != SECRETS[cloud],
        "multi_region": region_key == "Multi-region",
        "preview": _value(answers, "F4").startswith("+ preview"),
        "db_todo": bool(_value(answers, "D3")) and (db is None or cloud == "azure" and "azure" not in db),
    }
    v |= {k: "yes" for k, on in flags.items() if on}
    if db and not (cloud == "azure" and "azure" not in db):
        v |= {"db": db["engine"], "db_version": str(db["version"]), "db_family": db["family"], "db_port": str(db["port"])}
        v |= {"db_gcp": db["gcp"]} if "gcp" in db else {}
        v |= {"db_azure": str(db["azure"])} if "azure" in db else {}
    return {f"pack.tf_{k}": x for k, x in v.items()}


def make_targets(v: dict) -> tuple[str, str, str]:
    """(.PHONY names, the Makefile block, the setup line) for the starter's targets: `tf-*` in a monorepo, bare in
    an infra repo. Only the validated slug and fixed text reach a recipe line."""
    n = "tf-" if v.get("pack.tf_monorepo") else ""
    tool = "OpenTofu" if v["pack.tf_engine"] == "opentofu" else "Terraform"
    lines = [
        f"# ---- Infrastructure ({tool}): `make {n}plan ENV=staging`; {v['pack.tf_dir']}/README"
        + (".md" if n else " section of README.md")
        + " has the first-day steps ----",
        f"ENV ?= {v['pack.tf_envs'].split()[0]}",
        f"TF ?= {v['pack.tf_bin']}",
        f"TF_DIR ?= {v['pack.tf_dir']}",
        f"TF_BACKEND_TYPE = {v['pack.tf_backend']}",
        "TF_BACKEND = env/$(ENV).$(TF_BACKEND_TYPE).tfbackend",
        "TF_VARS = env/$(ENV).tfvars",
        "",
        f"{n}env:",
        f'\t@test -f $(TF_DIR)/$(TF_VARS) || {{ echo "No $(TF_DIR)/$(TF_VARS). ENV is one of: {v["pack.tf_envs"]}"; exit 1; }}',
        '\t@! grep -q CHANGE_ME $(TF_DIR)/$(TF_BACKEND) || { echo "$(TF_DIR)/$(TF_BACKEND) still says CHANGE_ME: put in the state bucket from make '  # noqa: E501  (one recipe or sentence line)
        + n
        + 'bootstrap (see the bootstrap steps)."; exit 1; }',
    ]
    phony = [f"{n}env"]
    for name, about, recipe in TARGETS:
        deps = {"plan": f"{n}init", "check": f"{n}fmt {n}validate {n}lint {n}scan"}.get(name, f"{n}env" if name in NEEDS_ENV else "")
        lines += ["", f"{n}{name}:{(' ' + deps) if deps else ''} ## {about.format(n=n, tool=tool)}"]
        lines += [f"\t{line.replace('{n}', n)}" for line in recipe]
        phony.append(f"{n}{name}")
    setup = "\t$(TF) -chdir=$(TF_DIR) init -backend=false -input=false" if not n else ""
    return " ".join(phony), "\n".join(lines), setup


def _render(path: Path, profile: dict, values: dict, name: str) -> str:
    return render(path.read_text(encoding="utf-8"), profile, name=name, pack_values=values)


def plan(repo: dict, profile: dict, templates: Path, data: dict | None = None, apps: dict | None = None) -> tuple[dict, dict, dict]:
    """({relpath: (content, mode)}, `pack.*` values for the shared templates, values for the tool list)."""
    prefix = target(repo, profile)
    if prefix is None:
        return {}, {}, {}
    data = data or load()
    v = values(repo, profile, data, prefix, apps)
    answers = confirmed_answers(profile)
    if v is None:
        why = unserved(profile)
        if why is None:
            return {}, {}, {}
        todo = (
            f"the infrastructure code is not generated: Buildstrata has a Terraform / OpenTofu starter for AWS, GCP and "
            f"Azure only, and this project has {why}. Write it by hand{' in `apps/infra/`' if prefix else ''}, or record the choice in an ADR first."  # noqa: E501  (one recipe or sentence line)
        )
        return {}, {"pack.infra_todo": todo}, {}
    base = templates / "infra"
    files: dict[str, tuple[str, int]] = {}
    tf_root = prefix
    sources = [(base / "root", tf_root), (base / v["pack.tf_cloud"], tf_root)]
    for folder, dest in sources:
        for f in sorted(p for p in folder.rglob("*") if p.is_file() and p.name != ".DS_Store"):
            rel = f.relative_to(folder).as_posix().removesuffix(".tmpl")
            if m := re.fullmatch(r"compute-(.+)\.tf", rel):
                if m.group(1) != v["pack.tf_compute"]:
                    continue
            label = f"infra/{f.relative_to(base).as_posix()}"
            for env in v["pack.tf_envs"].split() if "ENV" in rel else [None]:
                ev = {**v, "pack.tf_env": env} if env else v
                if env:
                    ev["pack.tf_env_size"] = "large" if env == "production" else "small"
                out = _render(f, profile, ev, label)
                if not out.strip():
                    continue
                name = dest + rel.replace("ENV", env or "").replace("BACKEND", v["pack.tf_backend"])
                files[name] = (out, 0o755 if out.startswith("#!") else 0o644)
    section = _render(base / "README.md.tmpl", profile, v, "infra/README.md.tmpl")
    phony, make, setup = make_targets(v)
    shared = {"pack.infra_phony": phony, "pack.infra_make": make}
    if prefix:
        files[prefix + "README.md"] = (f"# {(profile.get('project') or {}).get('slug')}: infrastructure\n\n" + section, 0o644)
        shared["pack.infra_section"] = (
            "## Infrastructure\n\n"
            f"The {'OpenTofu' if v['pack.tf_engine'] == 'opentofu' else 'Terraform'} code is in `infra/`. "
            "`infra/README.md` has the one-time bootstrap, the `make tf-*` targets and what is not generated yet."
        )
    else:
        shared["pack.infra_section"] = section.rstrip("\n")
        shared["pack.infra_setup"] = setup
    if _value(answers, "N1") == "GitHub Actions":
        files[WORKFLOW] = (_render(base / "infra.yml.tmpl", profile, v, "infra/infra.yml.tmpl"), 0o644)
    files[RUNBOOK] = (_render(base / "restore.md.tmpl", profile, v, "infra/restore.md.tmpl"), 0o644)
    shared |= {k: x for k, x in v.items() if k in ("pack.tf_infra_repo", "pack.tf_engine")}
    # data/repo-tools.yaml's `answers` read these: mise.toml and scripts/check-tools.sh then pin the engine, TFLint and Trivy
    return files, shared, {k: x for k, x in v.items() if k in ("pack.tf_engine", "pack.tf_infra_repo")}
