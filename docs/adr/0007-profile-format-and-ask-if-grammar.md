# 7. Project profile in quoted YAML; `ask_if` is a small purpose-built grammar

Status: Proposed

## Context
`buildstrata:bootstrap` asks about 150 questions and saves the answers. Two formats are hard to change once projects and contributors depend on them:

- the answers file, `project-profile.yaml`, which generation (PR 2), every generated repo and `buildstrata:architect` read;
- the condition on each question in `data/questionnaire.yaml` that says when it is asked (`ask_if`), which contributors from other teams edit and templates reuse in `{{#if}}` blocks.

Needs: Python stdlib plus PyYAML only; readable by non-developers; no `eval`; clean diffs; each answer keeps where it came from. The options and sources are in the [research note](../research/2026-12-24-profile-format-and-ask-if-grammar.md).

## Decision
**Conditions.** `ask_if` uses this grammar, implemented in `skills/bootstrap/scripts/conditions.py`:

```
always | never | clause (( and | or ) clause)*      -- `and` binds tighter than `or`
clause: QID = v | QID != v | QID includes v | QID set
```

- Matching ignores case. `=` is true when any answer starts with `v`, `includes` when any answer contains `v`, `!=` when the question is answered and an answer does not start with `v`, `set` when it is answered. Every clause on an unanswered question is false.
- Only confirmed answers drive conditions: a PRD pre-fill not yet confirmed (`source: prd` without `confirmed: true`) counts as unanswered.
- `ask_when` stays beside it as the human wording; a test maps each `ask_when` phrase to its `ask_if`.
- `scripts/check.py` fails on any `ask_if` that does not parse.

**Answers file.** `project-profile.yaml` is YAML in the shape of `skills/bootstrap/references/profile.md`:

- `status` (`draft` | `approved`), `approved_by`, `approved_at`, `project {name, slug}`, `repos`, `extra_questions`, `open_questions`;
- `answers: {<id>: {value, source, quote?, confirmed?, other?, assumed?}}`, where `value` is the exact option text (a list for multi-select) and `source` is `user`, `prd`, `architect` or `default`.
- Every value is written as quoted text. `questionnaire.py next` stops on a value that is not text, and `check` rejects it, because YAML 1.1 reads a bare `Yes` or `No` as true or false.
- The profile is validated by `questionnaire.py check` against the questionnaire, not by JSON Schema.

## Options considered
- **JSONLogic:** no `eval`, but rules are JSON trees nobody reads at a glance; Python ports are stale and differ from the JavaScript one.
- **CEL:** safe and well specified, but its Python port brings compiled dependencies.
- **simpleeval (runner-up):** safe enough and dependency-free, but third-party, written in Python syntax, and the templates would need it too.
- **Jinja2 or JavaScript `when` (copier, cookiecutter, Yeoman):** these run template or script code, and need Jinja2 or Node.
- **JSON answers file (runner-up):** no type traps, but no comments, and a different format from the one `architect` already writes.
- **JSON Schema validation:** `jsonschema` is not stdlib. **TOML:** stdlib cannot write it.

## Consequences
- We own the parser: about 60 lines with its own tests. A new operator is a code change, a test and an update to this ADR.
- `=` is a prefix match, so `C1 = Yes` also matches an option "Yes, but ...". Questions must not have two options where one is the start of the other, unless the condition means both.
- Writers (Claude, people, the architect) must quote values. `next` and `check` catch a missed quote; nothing fixes it silently.
- A script that loads and rewrites the profile loses comments. Scripts read it; only Claude and people write it.
- Changing a field name or a `source` value later is a migration for every generated repo, so such a change needs a new ADR.
