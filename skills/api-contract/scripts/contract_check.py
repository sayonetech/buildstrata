#!/usr/bin/env python3
"""Check an API contract handoff (buildstrata:api-contract, ADR 0052).

Usage:
  contract_check.py owner --spec <spec.md> --contract <openapi.yaml> --changelog <changelog.md> [--previous <last version>]
  contract_check.py fetch <owner name> <owner repo url or path> <tag> [--path openapi.yaml] [<consumer dir>]
  contract_check.py verify [<consumer dir>]

owner: in the repo that serves the API. The spec's `Touches:` includes API and a `Consumers:` line names every repo
or service that calls it; the contract is OpenAPI 3.1 with a semver `info.version`; the API changelog has a heading
for that version (`## 1.3.0` or `## 1.3.0 (date)`) with at least one line under it; with --previous, the version
is higher than the last tagged one. Contracts are read as block-style YAML.
fetch: in a consumer repo. Copies the owner's contract at a tag into contracts/<owner>/openapi.yaml and records the
repo, tag, commit and sha256 in contracts/lock.json (git fetch --depth 1; nothing else is pulled). The repo is an
https or ssh URL, an scp-style address or a local path, with no credentials in it; a tag that now points at
another commit than the lock records is refused.
verify: in a consumer repo, for CI. Every contracts/<owner>/openapi.yaml has a lock entry and still has the recorded
sha256. It catches edits to a copy, not a lock rewritten along with it. Consumers never edit a copy; a new version
is a new fetch.

Prints one line of JSON and exits 0 when sound, 1 when it has problems, 2 on bad usage, an unreadable file or a
failed fetch (message on stderr). The breaking-change check, the mock server and the client generators are the
pinned tools ADR 0052 names; this script does not reimplement them. Standard library only.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
LOCK = Path("contracts") / "lock.json"
MAX_BYTES = 10 * 1024 * 1024
EMPTY = re.compile(r"^(?:none|n/?a|tbd|tbc|-+|\u2013|\u2014)\.?$", re.I)
SCP = re.compile(r"^(?:[A-Za-z0-9._-]+@)?[A-Za-z0-9.-]+:(?!//)[^:]")
GIT_ENV_DROP = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_CONFIG_PARAMETERS")


def _unquote(value):
    value = value.split(" #", 1)[0].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _plain(line):
    """A spec line without list marker, bold or code marks: `- **Touches:** UI` reads as `Touches: UI`."""
    line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line.strip())
    return line.replace("**", "").replace("__", "").replace("`", "").strip()


def _field(spec_text, name):
    """The value of the first `name:` line, plus any bullet list right under an empty one, or None."""
    lines = spec_text.replace("\r\n", "\n").split("\n")
    for i, line in enumerate(lines):
        plain = _plain(line)
        if plain.lower().startswith(name.lower() + ":"):
            value = plain[len(name) + 1 :].strip().rstrip(".").strip()
            if value:
                return [v.strip() for v in re.split(r"[,;]", value) if v.strip()]
            items = []
            for nxt in lines[i + 1 :]:
                if not nxt.strip():
                    if items:
                        break
                    continue
                if not re.match(r"^\s*[-*+]\s+", nxt):
                    break
                items.append(_plain(nxt).rstrip(".").strip())
            return [v for v in items if v]
    return None


def openapi_version(contract_text):
    m = re.search(r"^openapi:\s*(.+)$", contract_text, re.M)
    return _unquote(m.group(1)) if m else None


def info_version(contract_text):
    """`version` directly under the top-level `info:` key (not one nested deeper)."""
    lines = contract_text.replace("\r\n", "\n").split("\n")
    for i, line in enumerate(lines):
        if re.match(r"^info:\s*(?:#.*)?$", line):
            indent = None
            for child in lines[i + 1 :]:
                if not child.strip() or child.lstrip().startswith("#"):
                    continue
                width = len(child) - len(child.lstrip(" "))
                if width == 0:
                    return None
                indent = width if indent is None else indent
                m = re.match(r"^\s*version:\s*(.+)$", child)
                if width == indent and m:
                    return _unquote(m.group(1))
    return None


def changelog_has(changelog_text, version):
    """A heading for the version with a non-heading line under it (subsections such as `### Added` count)."""
    lines = changelog_text.replace("\r\n", "\n").split("\n")
    head = re.compile(rf"^(#{{1,4}})\s+\[?v?{re.escape(version)}\]?(?:\s|\(|$)")
    for i, line in enumerate(lines):
        m = head.match(line)
        if m:
            level = len(m.group(1))
            for nxt in lines[i + 1 :]:
                sub_head = re.match(r"^(#+)\s", nxt)
                if sub_head:
                    if len(sub_head.group(1)) <= level:
                        return False
                    continue
                if nxt.strip():
                    return True
            return False
    return False


def _semver_key(version):
    core = re.match(r"^(\d+)\.(\d+)\.(\d+)", version or "")
    return tuple(int(x) for x in core.groups()) if core else None


def check_owner(spec_text, contract_text, changelog_text, previous=None):
    problems = []
    touches = [t.lower() for t in (_field(spec_text, "Touches") or [])]
    if "api" not in touches:
        problems.append("the spec's `Touches:` line does not include API")
    consumers = [c for c in (_field(spec_text, "Consumers") or []) if not EMPTY.match(c)]
    if not consumers:
        problems.append("the spec has no `Consumers:` line naming every repo or service that calls the API")
    if contract_text.lstrip().startswith("{") or re.search(r"^info:\s*\{", contract_text, re.M):
        problems.append("the contract is JSON or flow-style YAML; this check reads block-style YAML only")
        return {"ok": False, "version": None, "consumers": consumers, "problems": problems}
    oa = openapi_version(contract_text)
    if not oa or not re.fullmatch(r"3\.1(?:\.\d+)?", oa):
        problems.append(f"the contract is not OpenAPI 3.1 (openapi: {oa})")
    version = info_version(contract_text)
    if not version or not SEMVER.match(version):
        problems.append(f"info.version is not semver (needed for the breaking-change check): {version}")
    else:
        if not changelog_has(changelog_text, version):
            problems.append(f"the changelog has no entry for {version} (a `## {version}` heading with what changed)")
        if previous is not None:
            previous = re.sub(r"^(?:api-)?v", "", previous.strip())  # the tag name as `git tag --list` prints it
            before = _semver_key(previous)
            if before is None:
                problems.append(f"--previous is not semver: {previous}")
            elif _semver_key(version) <= before:
                problems.append(f"info.version {version} is not higher than the last tagged {previous}")
    return {"ok": not problems, "version": version, "consumers": consumers, "problems": problems}


def _git(*args, cwd=None):
    env = {k: v for k, v in os.environ.items() if k not in GIT_ENV_DROP}
    env.update({"GIT_ALLOW_PROTOCOL": "https:ssh:file", "GIT_TERMINAL_PROMPT": "0"})
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, env=env, timeout=300)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"git {args[0]} timed out") from None
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return r.stdout


def _check_owner_name(owner):
    if not isinstance(owner, str) or not OWNER.fullmatch(owner) or ".." in owner or owner == "lock.json":
        raise ValueError(f"owner name must be a plain repo name: {owner!r}")


def _repo_source(repo):
    """The repo as git should fetch it. Refuses credentials in a URL, remote helpers and plaintext protocols."""
    if not repo or repo.startswith("-"):
        raise ValueError(f"not a repo: {repo!r}")
    if "::" in repo:
        raise ValueError(f"remote helpers are not allowed: {repo!r}")
    scheme = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*)://([^/]*)", repo)
    if scheme:
        kind, authority = scheme.group(1).lower(), scheme.group(2)
        if kind not in ("https", "ssh", "file"):
            raise ValueError(f"use an https or ssh URL, not {kind}://")
        userinfo = authority.rpartition("@")[0]
        if (kind == "https" and userinfo) or ":" in userinfo:
            raise ValueError("the repo URL holds credentials; use a git credential helper instead")
        return repo
    if Path(repo).exists():
        return str(Path(repo).resolve())
    if SCP.match(repo):
        return repo
    raise ValueError(f"not an https or ssh URL, scp-style address or local path: {repo!r}")


def _blob(tmp, path):
    """The file at `path` in FETCH_HEAD, which must be a regular file (not a folder, link or submodule)."""
    listing = _git("ls-tree", "FETCH_HEAD", "--", path, cwd=tmp).decode(errors="replace").strip()
    m = re.match(r"^(\d{6}) (\w+) ([0-9a-f]+)\t", listing)
    if not m or m.group(2) != "blob" or m.group(1) not in ("100644", "100755"):
        raise RuntimeError(f"{path} is not a regular file at that tag")
    return _git("cat-file", "blob", m.group(3), cwd=tmp)


def _load_lock(consumer):
    """The lock as {owner: entry}, or None when there is none. Raises ValueError on a bad shape."""
    lock_path = consumer / LOCK
    if not lock_path.exists():
        return None
    if lock_path.is_symlink() or not lock_path.is_file():
        raise ValueError(f"{LOCK.as_posix()} is not a regular file")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if not isinstance(lock, dict):
        raise ValueError(f"{LOCK.as_posix()} is not a JSON object")
    for owner, entry in lock.items():
        _check_owner_name(owner)
        if not isinstance(entry, dict) or not isinstance(entry.get("sha256"), str):
            raise ValueError(f"{LOCK.as_posix()}: the entry for {owner} has no sha256")
        for key in ("repo", "tag", "commit", "path"):
            if key in entry and not isinstance(entry[key], str):
                raise ValueError(f"{LOCK.as_posix()}: {key} of {owner} is not a string")
    return lock


def _no_links(consumer, rel):
    """Refuse to write through a symlinked contracts folder, owner folder or file."""
    here = consumer
    for part in rel.parts:
        here = here / part
        if here.is_symlink():
            raise ValueError(f"{here} is a symlink; refusing to write through it")


def fetch(consumer, owner, repo, tag, path="openapi.yaml"):
    """Copy the owner's contract at `tag` into the consumer and record it in the lock. Returns the lock entry."""
    _check_owner_name(owner)
    for value in (tag, path):
        if not value or value.startswith("-"):
            raise ValueError(f"not a tag or path: {value!r}")
    source = _repo_source(repo)
    consumer = Path(consumer)
    lock = _load_lock(consumer) or {}
    rel = Path("contracts") / owner / "openapi.yaml"
    _no_links(consumer, rel)
    _no_links(consumer, LOCK)
    _no_links(consumer, Path("contracts") / ".gitattributes")
    with tempfile.TemporaryDirectory() as tmp:
        _git("init", "-q", cwd=tmp)
        _git("fetch", "-q", "--depth", "1", "--", source, f"refs/tags/{tag}", cwd=tmp)
        commit = _git("rev-parse", "FETCH_HEAD^{commit}", cwd=tmp).decode().strip()
        data = _blob(tmp, path)
    if len(data) > MAX_BYTES:
        raise RuntimeError(f"{path} is larger than {MAX_BYTES} bytes")
    old = lock.get(owner)
    if old and old.get("tag") == tag and old.get("commit") not in (None, commit):
        raise RuntimeError(f"tag {tag} now points at {commit[:12]}, not {old['commit'][:12]} as locked; ask the owner")
    (consumer / rel).parent.mkdir(parents=True, exist_ok=True)
    attributes = consumer / "contracts" / ".gitattributes"
    if not attributes.exists():
        attributes.write_text("* -text\n", encoding="utf-8")
    (consumer / rel).write_bytes(data)
    entry = {"repo": repo, "tag": tag, "commit": commit, "sha256": hashlib.sha256(data).hexdigest(), "path": rel.as_posix()}
    lock[owner] = entry
    (consumer / LOCK).write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return entry


def verify(consumer):
    """Every copy has a lock entry and its recorded sha256. The path in the lock is ignored: copies live at
    contracts/<owner>/openapi.yaml, so a lock cannot point the check at another file."""
    consumer = Path(consumer)
    lock = _load_lock(consumer)
    contracts = consumer / "contracts"
    on_disk = sorted(p.parent.name for p in contracts.glob("*/openapi.yaml")) if contracts.is_dir() else []
    problems = []
    if lock is None:
        problems += [f"{owner}: contracts/{owner}/openapi.yaml has no {LOCK.as_posix()} (fetch it)" for owner in on_disk]
        return {"ok": not problems, "contracts": [], "problems": problems}
    problems += [f"{owner}: contracts/{owner}/openapi.yaml has no lock entry (fetch it)" for owner in on_disk if owner not in lock]
    root = contracts.resolve()
    for owner, entry in sorted(lock.items()):
        rel = f"contracts/{owner}/openapi.yaml"
        copy = consumer / rel
        if copy.is_symlink() or copy.parent.is_symlink() or contracts.is_symlink():
            problems.append(f"{owner}: {rel} is a symlink (copies are plain files)")
        elif not copy.is_file():
            problems.append(f"{owner}: {rel} is missing (run fetch again)")
        elif root not in copy.resolve().parents or copy.stat().st_size > MAX_BYTES:
            problems.append(f"{owner}: {rel} is outside contracts/ or too large")
        elif hashlib.sha256(copy.read_bytes()).hexdigest() != entry["sha256"]:
            problems.append(f"{owner}: the copy differs from {entry.get('tag')} (never edit it; fetch the new version)")
    return {"ok": not problems, "contracts": sorted(lock), "problems": problems}


def _read(path):
    return Path(path).read_text(encoding="utf-8-sig")


def _opt(args, name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 >= len(args):
            raise SystemExit(2)
        value = args[i + 1]
        del args[i : i + 2]
        return value
    return default


USAGE = __doc__.split("\n\n")[1]


def main(argv):
    args = list(argv[1:])
    if not args or args[0] not in ("owner", "fetch", "verify"):
        print(USAGE, file=sys.stderr)
        return 2
    mode = args.pop(0)
    try:
        if mode == "owner":
            spec, contract, log = _opt(args, "--spec"), _opt(args, "--contract"), _opt(args, "--changelog")
            previous = _opt(args, "--previous")
            if not (spec and contract and log) or args:
                print(USAGE, file=sys.stderr)
                return 2
            result = check_owner(_read(spec), _read(contract), _read(log), previous)
        elif mode == "fetch":
            path = _opt(args, "--path", "openapi.yaml")
            if len(args) not in (3, 4):
                print(USAGE, file=sys.stderr)
                return 2
            entry = fetch(args[3] if len(args) == 4 else ".", args[0], args[1], args[2], path)
            result = {"ok": True, "entry": entry, "problems": []}
        else:
            if len(args) > 1:
                print(USAGE, file=sys.stderr)
                return 2
            result = verify(args[0] if args else ".")
    except SystemExit:
        print(USAGE, file=sys.stderr)
        return 2
    except (OSError, UnicodeDecodeError, ValueError, RuntimeError, json.JSONDecodeError) as e:
        print(f"contract_check.py: {e}", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
