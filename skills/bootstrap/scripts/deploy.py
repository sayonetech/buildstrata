"""The `pack.deploy_*` values the deploy, rollback and release workflows see (ADR 0026).

A repo that runs an app (kind backend, web, or apps) gets them when N1 is GitHub Actions and it has a stack pack.
They say where the images go (F2), how they are deployed (F2 x F3, data/deploy.yaml), and what the migration job runs
(N6, D3). Templates choose with `{{#if pack.deploy_target = ecs}}` and friends; the values are kept short and none is a
prefix of another, since `=` compares as "starts with".

    pack.deploy            "yes": this repo deploys an app (docs/deploy.md, the runbooks, the README section)
    pack.deploy_target     ecs | ec2 | express | cloudrun | aca | todo; unset when no deploy workflow is generated
    pack.deploy_cloud      aws | gcp | azure, with deploy_target
    pack.deploy_todo       why no deploy workflow is generated (Markdown prose), when deploy_target is unset
    pack.deploy_hosted     "yes" when a cloud is chosen (F2 is not Not yet): the runbooks apply (ADR 0039)
    pack.deploy_matrix     the apps, as a JSON list for a `strategy.matrix.include`
    pack.deploy_main_app   the app whose URL the EC2 deploy smoke-checks (backend when there is one)
    pack.deploy_smoke_path that app's smoke path: /readyz for a backend (decided project-wide), else its health path
    pack.deploy_migrate_app        the app whose image runs the migration
    pack.deploy_migrate            the migration command in that image, shell-quoted
    pack.deploy_migrate_json       the same as a JSON array (an ECS command override)
    pack.deploy_migrate_todo       "yes" when a migration is needed but not generated for this pack or cloud
    pack.deploy_backup             "rds" when the migration job snapshots RDS first (F2 AWS, D3 in data/deploy.yaml)
    pack.deploy_no_migrate         the backend pack's id when there is a database but the pack names no migration
                                   command: no migration step is generated, and the docs say so (#155)
    pack.deploy_apps               the apps this repo releases, space-separated (an EC2 deploy restarts only these)
    pack.deploy_platform           the image platform the servers run (linux/arm64 on AWS's Graviton starter)
    pack.deploy_runner             the GitHub-hosted runner the build job uses: one of that processor type
"""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

import infra
import yaml

DATA = Path(__file__).resolve().parents[3] / "data" / "deploy.yaml"
APP_KINDS = ("backend", "web", "apps")
CLOUDS = {"AWS": "aws", "GCP": "gcp", "Azure": "azure"}
READY_PATH = "/readyz"  # the backend readiness path, decided project-wide


def load(path: Path = DATA) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _value(answers: dict, qid: str) -> str:
    value = (answers.get(qid) or {}).get("value")
    return str(value) if value not in (None, "") else ""


def _starts(value: str, prefixes) -> str | None:
    """The first of `prefixes` that `value` starts with (case-insensitive), as conditions.py compares."""
    return next((p for p in prefixes if value.lower().startswith(p.lower())), None)


def deploy_values(repo: dict, served: list[tuple[dict, str]], answers: dict, data: dict | None = None) -> dict[str, str]:
    """The `pack.deploy_*` values for one repo; {} when it does not deploy an app with GitHub Actions."""
    if repo["kind"] not in APP_KINDS or not served or not _value(answers, "N1").startswith("GitHub Actions"):
        return {}
    data = data or load()
    apps = []
    for pack, prefix in served:
        kind = prefix.split("/")[1] if prefix else repo["kind"]
        if kind not in ("backend", "web"):  # a mobile app is not deployed from here
            continue
        backend = kind == "backend"
        health = pack.get("health") or {}
        apps.append(
            {
                "app": kind,
                "context": prefix.rstrip("/") or ".",
                "port": int(health.get("port") or 8000),
                "health_path": health.get("path") or "/",
                "smoke_path": READY_PATH if backend else health.get("path") or "/",
                # an apps repo serves its web app on its own URL; a repo with one app has one URL
                "url_var": "WEB_URL" if repo["kind"] == "apps" and not backend else "APP_URL",
                "pack": pack,
            }
        )
    if not apps:
        return {}
    main = next((a for a in apps if a["app"] == "backend"), apps[0])
    out = {"pack.deploy": "yes"}
    cloud_answer = _value(answers, "F2")
    cloud = next((c for name, c in CLOUDS.items() if cloud_answer.startswith(name)), None)
    if cloud_answer.startswith("Not yet"):  # ADR 0039
        out["pack.deploy_todo"] = (
            "Not hosted yet (F2 = Not yet (local only)): no deploy workflow and no infra repo. "
            "Re-run `buildstrata:bootstrap` with a cloud to add them."
        )
        return out
    out["pack.deploy_hosted"] = "yes"  # a cloud is chosen: the runbooks apply (local only gets none, ADR 0039)
    if cloud is None:
        out["pack.deploy_todo"] = f"no deploy workflow is generated for {cloud_answer or 'an unanswered cloud (F2)'}. " + (
            "Vercel and Netlify deploy from their own git integration: connect the repo there."
            if cloud_answer.startswith("Vercel")
            else "Add a deploy job by hand that builds the image, migrates after a backup, deploys, and checks the app."
        )
        return out
    if not _value(answers, "F11").startswith("Dockerfile per app"):
        out["pack.deploy_todo"] = (
            f"no deploy workflow is generated: the apps have no Dockerfile (F11 is {_value(answers, 'F11') or 'unanswered'}). "
            "Add a Dockerfile per app, or a deploy job by hand."
        )
        return out
    targets = data["targets"].get(cloud_answer.split()[0], {})
    compute = _value(answers, "F3")
    target = targets.get(_starts(compute, targets) or "", "todo")
    out["pack.deploy_target"] = target
    out["pack.deploy_cloud"] = cloud
    out["pack.deploy_matrix"] = json.dumps([{k: v for k, v in a.items() if k != "pack"} for a in apps])
    for a in apps:  # each name becomes a Compose service and an <APP>_IMAGE variable on the server
        if not re.fullmatch(r"[a-z][a-z0-9_]*", a["app"]):
            raise ValueError(f"app name {a['app']!r}: use lower-case letters, digits and _ only")
    out["pack.deploy_apps"] = " ".join(a["app"] for a in apps)  # the apps this repo releases, and only those (#136)
    # the servers' processor type (data/infra.yaml `architecture`, #135): the images are built for it, on a runner of it
    arch = infra.load()["architecture"].get(cloud)
    if arch is None:
        raise ValueError(f"data/infra.yaml `architecture` has no entry for {cloud}: add the processor type of its servers")
    out["pack.deploy_platform"] = f"linux/{arch}"
    out["pack.deploy_runner"] = "ubuntu-24.04-arm" if arch == "arm64" else "ubuntu-latest"
    out["pack.deploy_main_app"] = main["app"]
    out["pack.deploy_smoke_path"] = main["smoke_path"]
    # N6: the backend's migration, run once in its new image before any app moves (D3 set: there is a database)
    migrating = next((a for a in apps if a["app"] == "backend" and a["pack"]["commands"].get("migrate")), None)
    if migrating and _value(answers, "D3"):
        command = data["migrate"].get(migrating["pack"]["id"])
        out["pack.deploy_migrate_app"] = migrating["app"]
        if command and cloud == "aws" and target in ("ecs", "ec2", "express"):
            out["pack.deploy_migrate"] = shlex.join(command)
            out["pack.deploy_migrate_json"] = json.dumps(command)
            if _starts(_value(answers, "D3"), data["rds"]):
                out["pack.deploy_backup"] = "rds"
        else:
            out["pack.deploy_migrate_todo"] = "yes"
    elif _value(answers, "D3") and not _value(answers, "D3").startswith("None"):
        # a backend whose pack names no migration command (#155): no migration step, and the docs say so
        backend = next((a for a in apps if a["app"] == "backend"), None)
        if backend:
            out["pack.deploy_no_migrate"] = str(backend["pack"].get("id") or backend["pack"].get("name") or "backend")
    return out
