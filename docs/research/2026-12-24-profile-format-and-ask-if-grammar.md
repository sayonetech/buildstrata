# How should bootstrap store answers, and how should a question say when it is asked?
Date: 2026-12-24   Needs: (1) scripts use Python 3 stdlib plus PyYAML only (the bootstrap spec); (2) contributors from other teams edit `data/questionnaire.yaml` by hand, so a condition must read like a sentence; (3) the same condition form drives `{{#if}}` blocks in templates, with no template engine; (4) no `eval` of text from a repo; (5) the answers file is written by Claude and by people, read by scripts, and diffs cleanly; (6) it keeps where each answer came from (user, PRD, architect, house default).

All sources seen 2026-12-24. "Local run" means tested on a developer machine with Python 3.14 and PyYAML 6.0.3.

## Options: the condition language (`ask_if`)

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| JSONLogic | Rules are JSON trees, e.g. `{"==":[{"var":"C1"},"Yes"]}`; "We never eval()" ([jsonlogic.com](https://jsonlogic.com/)). No formal spec; one Python port says the others "don't emulate all the JavaScript operator behaviors quite right" ([panzi-json-logic](https://github.com/panzi/panzi-json-logic)) | MIT | Python ports: `json-logic` last released 2015, `panzi-json-logic` 2021 (PyPI) |
| CEL | `C1 == "Yes" && "x" in F3`; spec: memory-safe, terminating, side-effect free ([langdef](https://github.com/google/cel-spec/blob/master/doc/langdef.md)). `cel-python` needs `google-re2`, `lark`, `jmespath`, `pendulum` ([cel-python](https://github.com/cloud-custodian/cel-python), PyPI) | Apache-2.0 | Yes (cel-python 0.5.0, 2026) |
| simpleeval | Python-like `C1 == 'Yes' and 'x' in F3`; one module, no deps; README: safety features "only apply to the expression" ([simpleeval](https://github.com/danthedeckie/simpleeval)) | MIT | Yes (1.0.8, 2026-09) |
| `eval` / `ast.literal_eval` | `eval` runs any code. `literal_eval` parses literals only, so no `==` or `and`, and is "not free from attack" ([ast docs](https://docs.python.org/3/library/ast.html)) | PSF | stdlib |
| Jinja2 expressions (copier, cookiecutter) | copier `when: "{{ license != 'none' }}"`, result read as a boolean ([copier configuring](https://copier.readthedocs.io/en/stable/configuring/)); needs Jinja2 | Not checked | Yes (copier 9.19.2, 2026-12) |
| Inquirer.js / Yeoman `when` | `when: (answers) => ...`, a JavaScript function ([Inquirer.js](https://github.com/SBoudrias/Inquirer.js)) | MIT | Yes |
| Purpose-built grammar | `C1 = Yes`, `A9 includes India`, `R6 set`, joined by `and` / `or`; about 60 stdlib lines (`skills/bootstrap/scripts/conditions.py`) | Apache-2.0 (ours) | Ours |

## Options: the answers file (`project-profile.yaml`)

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| YAML via PyYAML | YAML 1.1 ([pyyaml](https://github.com/yaml/pyyaml)): bare `yes/no/on/off` are booleans ([yaml.org bool](https://yaml.org/type/bool.html)). Local run: `safe_load` gives `C1: Yes` -> `True`, `0123` -> `83`; `safe_dump` quotes such strings, so files Python writes are safe; a load-dump round trip drops comments | MIT | Yes (6.0.5, 2026-12) |
| JSON (stdlib) | No type surprises, strict (a bad edit fails at load); no comments; no extra dependency | n/a | stdlib |
| YAML + JSON Schema | `jsonschema` is not stdlib and pulls `attrs`, `referencing`, `rpds-py` (PyPI 4.26.0) | MIT | Yes |
| TOML | `tomllib` reads only, "does not support writing TOML", 3.11+ ([tomllib](https://docs.python.org/3/library/tomllib.html)) | n/a | stdlib |

## Findings
- copier stores answers in `.copier-answers.yml` (YAML, "NEVER EDIT MANUALLY"); a question skipped by `when` is not recorded and an earlier answer is discarded ([copier](https://copier.readthedocs.io/en/stable/configuring/), seen 2026-12-24).
- cookiecutter stores a JSON replay file, `{"cookiecutter": {...}}` ([cookiecutter replay docs](https://github.com/cookiecutter/cookiecutter), seen 2026-12-24). It has no conditional-question key; conditions live in templates and hooks.
- spec-kit keeps decisions as Markdown (`.specify/memory/constitution.md`, `specs/<branch>/spec.md`, `plan.md`, `tasks.md`) ([spec-kit](https://github.com/github/spec-kit), seen 2026-12-24).
- get-shit-done moved to [open-gsd/gsd-core](https://github.com/open-gsd/gsd-core); it keeps `.planning/STATE.md` and `.planning/config.json` (seen 2026-12-24).
- Pattern: machine answers are YAML (copier) or JSON (cookiecutter, GSD); human decisions are Markdown. None of these keeps where an answer came from.
- Buildstrata already writes `project-profile.yaml` from `buildstrata:architect` (`skills/architect/references/output.md`), with exact option text and a `source` per answer.
- Local run: with an unquoted `C1: Yes`, `C1 = Yes` was false and the web-frontend questions were skipped silently. Fixed in the same PR: `questionnaire.py next` stops and names the value; `check` already rejected it.

## Not verified
- No primary source compares Claude's reliability writing YAML versus JSON ([structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) covers API decoding only).
- No condition library was installed or attacked; safety claims are from their docs.
- Whether copier renders `when` in a Jinja sandbox; cookiecutter's licence (not on PyPI).
- Yeoman's own `when` docs did not load; Inquirer.js is cited instead.

## Recommendation
- **Conditions: the purpose-built grammar.** It is the only option that meets needs 1, 3 and 4 together: no dependency, no `eval`, and the same words work in templates. It also reads like the existing `ask_when` sentences (need 2). Runner-up: simpleeval, which is safe enough and dependency-free, but it is a third-party module (needs 1), its Python syntax (`==`, quotes) is less readable for non-developers, and the templates would need it too.
- **Answers: YAML, every value quoted, validated by `questionnaire.py check`** against the questionnaire (known ids, exact option text, allowed sources), not by JSON Schema. It meets needs 1, 5 and 6, keeps comments for people, and matches what `architect` already writes. The YAML 1.1 boolean trap is closed by quoting and by `next`/`check` refusing non-text values. Runner-up: JSON, which has no type traps but no comments, and would change the format `architect` already writes.
