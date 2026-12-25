"""Template renderer for generated files.

    {{ID}}                       the confirmed answer (multi-select joined with ", "; `Other` prints the typed text)
    {{project.name}}             project name / slug from the profile's `project`
    {{approved.date}}            the day of the profile's `approved_at` (YYYY-MM-DD)
    {{repo.stack|esc}}           the stack of the repo being rendered (`repo=` argument); free text, so only with `|esc`
    {{ID|esc}}                   any value with `|esc` is JSON-escaped (ASCII only), for a double-quoted YAML or JSON string:
                                 `"... {{repo.stack|esc}} ..."`; free text never goes into a YAML file without it
    {{pack.<name>}}              a value of the repo's stack pack (`pack_values=` argument, see packs.pack_values)
    {{#if EXPR}}..{{else}}..{{/if}}   EXPR is a conditions.py expression; blocks nest, `{{else}}` is optional
                                 and belongs to the nearest open `{{#if}}`

A line holding only a block tag is removed whole, newline included. An unanswered placeholder raises
RenderError naming the template and the id. A result that is empty or whitespace means "do not write this file".
"""

from __future__ import annotations

import json
import re

from conditions import evaluate, referenced_ids
from questionnaire import confirmed_answers

PLACEHOLDER = re.compile(r"(?:[A-Z]+\d+[a-z]?|project\.(?:name|slug)|approved\.date|repo\.stack|pack\.[a-z][a-z0-9_]*)(?:\|esc)?")
ESCAPED_ONLY = {"repo.stack"}  # free text: only printable with |esc
TOKEN = re.compile(
    r"^[ \t]*(\{\{(?:#if [^{}]*|else|/if)\}\})[ \t]*(?:\n|\Z)"  # a block tag alone on its line
    r"|(?<!\$)\{\{([^{}]*)\}\}",  # `${{ ... }}` (GitHub Actions) is literal text
    re.MULTILINE,
)


class RenderError(ValueError):
    pass


def _tokens(text: str, name: str):
    """Yield ("text", s) | ("tag", inner) with inner like `#if EXPR`, `else`, `/if` or a placeholder id."""
    pos = 0
    for m in TOKEN.finditer(text):
        if m.start() > pos:
            yield "text", text[pos : m.start()]
        tag = m.group(1)[2:-2] if m.group(1) else m.group(2)
        yield "tag", tag.strip()
        pos = m.end()
    if pos < len(text):
        yield "text", text[pos:]


def _parse(text: str, name: str) -> list:
    """Tree of ("text", s), ("var", id), ("if", expr, then, else)."""
    root: list = []
    stack: list[tuple[str, list, list | None]] = []  # (expr, then, else) of open ifs
    cur = root
    for kind, val in _tokens(text, name):
        if kind == "text":
            cur.append(("text", val))
        elif val.startswith("#if "):
            stack.append((val[4:].strip(), [], None))
            cur = stack[-1][1]
        elif val == "else":
            if not stack or stack[-1][2] is not None:
                raise RenderError(f"{name}: unexpected {{{{else}}}}")
            expr, then, _ = stack[-1]
            stack[-1] = (expr, then, [])
            cur = stack[-1][2]
        elif val == "/if":
            if not stack:
                raise RenderError(f"{name}: {{{{/if}}}} without {{{{#if}}}}")
            expr, then, other = stack.pop()
            cur = stack[-1][2] if stack and stack[-1][2] is not None else (stack[-1][1] if stack else root)
            cur.append(("if", expr, then, other or []))
        elif PLACEHOLDER.fullmatch(val):
            cur.append(("var", val))
        else:
            raise RenderError(f"{name}: unknown tag {{{{{val}}}}}")
    if stack:
        raise RenderError(f"{name}: {{{{#if {stack[-1][0]}}}}} is never closed")
    return root


def _value(qid: str, profile: dict, answers: dict, name: str, repo: dict | None, pack_values: dict) -> str:
    qid, _, flt = qid.partition("|")
    if qid.startswith("pack."):
        value = pack_values.get(qid)
        if not value:
            raise RenderError(f"{name}: no value for {qid}")
    else:
        value = _plain(qid, profile, answers, name, repo, bool(flt))
    return json.dumps(value, ensure_ascii=True)[1:-1] if flt else value


def _plain(qid: str, profile: dict, answers: dict, name: str, repo: dict | None, escaped: bool) -> str:
    if qid.startswith("repo."):
        if qid in ESCAPED_ONLY and not escaped:
            raise RenderError(f"{name}: {{{{{qid}}}}} is free text; write {{{{{qid}|esc}}}}")
        v = (repo or {}).get(qid.split(".", 1)[1])
        if not v:
            raise RenderError(f"{name}: no value for {qid}")
        return str(v)
    if qid == "approved.date":
        day = str(profile.get("approved_at") or "")[:10]  # YAML may read an unquoted timestamp as a datetime
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise RenderError(f"{name}: no approval date (approved_at) for approved.date")
        return day
    if qid.startswith("project."):
        v = (profile.get("project") or {}).get(qid.split(".", 1)[1])
        if not v:
            raise RenderError(f"{name}: no value for {qid}")
        return str(v)
    a = answers.get(qid)
    if not isinstance(a, dict):
        raise RenderError(f"{name}: no confirmed answer for {qid}")
    raw = a.get("value")
    values = raw if isinstance(raw, list) else [raw]
    out = []
    for v in values:
        if v in (None, ""):
            continue
        if str(v).strip().lower() == "other" and a.get("other"):
            v = a["other"]
        out.append(str(v))
    if not out:
        raise RenderError(f"{name}: no confirmed answer for {qid}")
    return ", ".join(out)


def _emit(nodes: list, profile: dict, answers: dict, name: str, repo: dict | None, pack_values: dict) -> str:
    out = []
    for n in nodes:
        if n[0] == "text":
            out.append(n[1])
        elif n[0] == "var":
            out.append(_value(n[1], profile, answers, name, repo, pack_values))
        else:
            try:
                taken = evaluate(n[1], {**answers, **pack_values})
            except ValueError as e:
                raise RenderError(f"{name}: {e}") from e
            out.append(_emit(n[2] if taken else n[3], profile, answers, name, repo, pack_values))
    return "".join(out)


def render(text: str, profile: dict, name: str = "<template>", repo: dict | None = None, pack_values: dict[str, str] | None = None) -> str:
    # `pack.*` comes from the stack pack only, never from an answer of that name in the profile
    answers = {k: v for k, v in confirmed_answers(profile).items() if not str(k).startswith("pack.")}
    return _emit(_parse(text, name), profile, answers, name, repo, pack_values or {})


def placeholders(text: str) -> set[str]:
    """Ids (and project.name / project.slug / approved.date / pack.<name>) used in `{{...}}` and in `{{#if}}` expressions."""

    def walk(nodes: list) -> set[str]:
        found: set[str] = set()
        for n in nodes:
            if n[0] == "var":
                found.add(n[1].partition("|")[0])
            elif n[0] == "if":
                try:
                    found |= referenced_ids(n[1])
                except ValueError as e:
                    raise RenderError(f"bad condition: {e}") from e
                found |= walk(n[2]) | walk(n[3])
        return found

    return walk(_parse(text, "<template>"))
