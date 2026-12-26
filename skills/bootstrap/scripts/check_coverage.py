#!/usr/bin/env python3
"""Fail when a repo's unit-test coverage is below its target (issue #54). Generated into each repo as
`scripts/check-coverage.py`; standard library only, so it runs wherever the repo's own hooks run.

    python3 -I scripts/check-coverage.py [--config .buildstrata/coverage.json] [--scope all|logic] [--min N]

The test run (the pack's `coverage.run`, `make coverage`) writes a report; this script reads it and applies the
target from the project profile the same way for every stack:

- **Which files count.** `scope` picks `all` (the app's own code) or `logic` (where its logic lives: business logic
  for a backend, hooks, utils and state for a web app). Both are glob lists; `exclude` (tests, entry points) is taken
  out of either. `**` matches any number of folders, `*` anything within one, `{a,b}` either.
- **What is counted.** Lines with code (statements, for Go's profile). A line counts as covered when a test ran it.
- **Nothing in scope yet** (a fresh repo has no `services/`): passes, and says so. A typo in a glob shows up here.
- **No report** (the test run wrote none): fails. So does a report this script cannot read.

Config keys: `question`, `answer` (shown), `min` (percent), `scope`, `report` (path), `format` (`cobertura`, `lcov`,
`jacoco`, `go`, `simplecov`), `prefix` (put before each file the report names, for `jacoco`'s package paths),
`all`, `logic`, `exclude` (glob lists).

Exit 0 at or above the target, or nothing in scope; 1 below it or no report; 2 bad config or an unreadable report.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

# The XML reports come from this repo's own test run: whoever can plant one can already run code here. The script must
# run with the standard library only, so it uses ElementTree (it fetches no external entities).
import xml.etree.ElementTree as ET  # nosec B405
from pathlib import Path

FORMATS = ("cobertura", "lcov", "jacoco", "go", "simplecov")
SHOWN = 10  # the least-covered files listed


class Bad(Exception):
    """The config or the report cannot be used (exit 2)."""


# ---- globs --------------------------------------------------------------------------------------------------


def _braces(glob: str) -> list[str]:
    m = re.search(r"\{([^{}]*)\}", glob)
    if not m:
        return [glob]
    out = []
    for alt in m.group(1).split(","):
        out += _braces(glob[: m.start()] + alt + glob[m.end() :])
    return out


def _regex(glob: str) -> str:
    out, i = [], 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i):
            out.append(".*")
            i += 2
        elif glob[i] == "*":
            out.append("[^/]*")
            i += 1
        elif glob[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(glob[i]))
            i += 1
    return "".join(out)


def matcher(globs: list[str]):
    """A function telling whether a repo-relative path (with `/`) matches any of `globs`."""
    pats = [re.compile(_regex(g) + r"\Z") for glob in globs for g in _braces(glob)]
    return lambda path: any(p.match(path) for p in pats)


# ---- reports: each returns {repo-relative path: (lines with code, lines covered)} ---------------------------


def _rel(name: str, root: Path, prefix: str = "") -> str:
    name = name.replace("\\", "/")
    if os.path.isabs(name):
        try:
            name = Path(name).resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            return ""  # outside the repo: a dependency, never ours
    name = (prefix + name) if prefix else name
    return name.removeprefix("./")


def _add(files: dict, path: str, lines: dict) -> None:
    if not path:
        return
    seen = files.setdefault(path, {})
    for n, hit in lines.items():
        seen[n] = seen.get(n, False) or hit


def read_cobertura(text: str, root: Path, prefix: str) -> dict:
    files: dict = {}
    for cls in ET.fromstring(text).iter("class"):
        lines = {int(ln.get("number", "0")): int(ln.get("hits", "0")) > 0 for ln in cls.iter("line")}
        _add(files, _rel(cls.get("filename", ""), root, prefix), lines)
    return files


def read_lcov(text: str, root: Path, prefix: str) -> dict:
    files: dict = {}
    path, lines = "", dict[int, bool]()
    for raw in text.splitlines():
        if raw.startswith("SF:"):
            path, lines = _rel(raw[3:].strip(), root, prefix), {}
        elif raw.startswith("DA:"):
            n, hits = raw[3:].split(",")[:2]
            lines[int(n)] = lines.get(int(n), False) or int(float(hits)) > 0
        elif raw.strip() == "end_of_record":
            _add(files, path, lines)
            path, lines = "", {}
    return files


def read_jacoco(text: str, root: Path, prefix: str) -> dict:
    files: dict = {}
    for pkg in ET.fromstring(text).iter("package"):
        for src in pkg.iter("sourcefile"):
            lines = {
                int(ln.get("nr", "0")): int(ln.get("ci", "0")) > 0
                for ln in src.iter("line")
                if int(ln.get("mi", "0")) + int(ln.get("ci", "0")) > 0
            }
            name = f"{pkg.get('name')}/{src.get('name')}" if pkg.get("name") else src.get("name", "")
            _add(files, _rel(name, root, prefix), lines)
    return files


def _go_module(root: Path) -> str:
    try:
        for line in (root / "go.mod").read_text(encoding="utf-8").splitlines():
            if line.startswith("module "):
                return line.split()[1].strip('"') + "/"
    except OSError:
        pass
    return ""


def read_go(text: str, root: Path, prefix: str) -> dict:
    """Go's cover profile counts statements per block; a statement block is a unit here, as `go tool cover` counts."""
    module = _go_module(root)
    blocks: dict = {}
    for raw in text.splitlines()[1:]:
        m = re.match(r"(.+):(\d+\.\d+,\d+\.\d+) (\d+) (\d+)$", raw.strip())
        if not m:
            continue
        name = m.group(1)
        name = name[len(module) :] if module and name.startswith(module) else name
        key = m.group(2)  # start line.column, end line.column: two blocks on one line stay two, as in go tool cover
        stmts, hit = int(m.group(3)), int(m.group(4)) > 0
        path = _rel(name, root, prefix)
        if path:
            old = blocks.setdefault(path, {}).get(key, (stmts, False))
            blocks[path][key] = (stmts, old[1] or hit)
    files: dict[str, dict[int, bool]] = {}
    for path, bs in blocks.items():
        n = 0
        files[path] = {}
        for stmts, hit in bs.values():  # one entry per statement, so the totals are statement counts
            for _ in range(stmts):
                n += 1
                files[path][n] = hit
    return files


def read_simplecov(text: str, root: Path, prefix: str) -> dict:
    files: dict = {}
    for run in json.loads(text).values():
        for name, cov in (run.get("coverage") or {}).items():
            counts = cov.get("lines", []) if isinstance(cov, dict) else cov
            lines = {i + 1: (c or 0) > 0 for i, c in enumerate(counts) if c is not None and c != "ignored"}
            _add(files, _rel(name, root, prefix), lines)
    return files


READERS = {"cobertura": read_cobertura, "lcov": read_lcov, "jacoco": read_jacoco, "go": read_go, "simplecov": read_simplecov}


# ---- the check ----------------------------------------------------------------------------------------------


def load_config(path: Path) -> dict:
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Bad(f"{path}: {e}") from e
    if not isinstance(cfg, dict):
        raise Bad(f"{path}: must hold a JSON object")
    return validate(cfg, str(path))


def validate(cfg: dict, path: str) -> dict:
    """Raise Bad naming the first problem; return cfg when it can be used."""
    if cfg.get("format") not in FORMATS:
        raise Bad(f"{path}: format must be one of {', '.join(FORMATS)}")
    if not isinstance(cfg.get("min"), (int, float)) or not 0 < cfg["min"] <= 100:
        raise Bad(f"{path}: min must be a percentage above 0")
    for key in ("all", "logic", "exclude"):
        if not isinstance(cfg.get(key, []), list) or not all(isinstance(g, str) for g in cfg.get(key, [])):
            raise Bad(f"{path}: {key} must be a list of globs")
    if cfg.get("scope") not in ("all", "logic") or not cfg.get(cfg.get("scope")):
        raise Bad(f"{path}: scope must be `all` or `logic`, and name a non-empty glob list")
    if not isinstance(cfg.get("report"), str) or not cfg["report"]:
        raise Bad(f"{path}: report must be the path the test run writes")
    return cfg


def check(cfg: dict, root: Path, out=print) -> int:
    report = root / cfg["report"]
    if not report.is_file():
        out(f"Coverage: no report at {cfg['report']}. Run the tests with coverage first (make coverage).")
        return 1
    try:
        files = READERS[cfg["format"]](report.read_text(encoding="utf-8"), root, cfg.get("prefix", ""))
    except (ValueError, KeyError, ET.ParseError, AttributeError, TypeError) as e:
        raise Bad(f"{cfg['report']}: not a readable {cfg['format']} report ({e})") from e
    inside, outside = matcher(cfg[cfg["scope"]]), matcher(cfg.get("exclude", []))
    picked = {p: ls for p, ls in files.items() if inside(p) and not outside(p) and ls}
    globs = ", ".join(cfg[cfg["scope"]])
    target = f"{cfg['min']:g}%"
    if not picked:
        out(f"Coverage: no code in scope yet ({globs}), so there is nothing to measure. Target: {target}.")
        return 0
    total = sum(len(ls) for ls in picked.values())
    covered = sum(sum(ls.values()) for ls in picked.values())
    pct = 100.0 * covered / total
    rows = sorted(picked.items(), key=lambda kv: sum(kv[1].values()) / len(kv[1]))
    for path, ls in rows[:SHOWN]:
        out(f"  {100.0 * sum(ls.values()) / len(ls):5.1f}%  {path}")
    unit = "statements" if cfg["format"] == "go" else "lines"
    verdict = "passes" if pct + 1e-9 >= cfg["min"] else "is below the target"
    out(f"Coverage: {pct:.1f}% of {total} {unit} in {len(picked)} files ({globs}) {verdict} of {target}.")
    if cfg.get("answer"):
        out(f"Target from {cfg.get('question', 'the profile')}: {cfg['answer']}")
    return 0 if pct + 1e-9 >= cfg["min"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fail when unit-test coverage is below the repo's target")
    ap.add_argument("--config", default=".buildstrata/coverage.json")
    ap.add_argument("--scope", choices=("all", "logic"), help="override the scope the profile chose")
    ap.add_argument("--min", type=float, help="override the target percentage")
    args = ap.parse_args(argv)
    try:
        cfg = load_config(Path(args.config))
        if args.scope:
            cfg["scope"] = args.scope
        if args.min is not None:
            cfg["min"] = args.min
        return check(validate(cfg, args.config), Path.cwd())
    except Bad as e:
        print(f"Coverage: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
