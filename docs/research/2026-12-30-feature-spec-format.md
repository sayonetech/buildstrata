# What a feature spec adds to the Superpowers design doc: criteria form, ids and sections

Date: 2026-12-30   Needs: `buildstrata:spec-template` (#173) adds sections to the spec `superpowers:brainstorming`
writes, without editing Superpowers. A standard-library script (`spec_check.py`) must be able to check them, and later
skills (`plan-check`, `chrome-verify`, the `acceptance-criteria-tracer` agent) read the same criteria. The people who
approve a spec are not all engineers. It has to work for web, API and mobile features. Ideas come from Kiro and
spec-kit, credited and never copied in.

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| A. EARS only (Kiro) | Kiro's `requirements.md` uses "WHEN [condition/event] THE SYSTEM SHALL [expected behavior]" ([Kiro, feature specs](https://kiro.dev/docs/specs/feature-specs/)). EARS has six patterns, keyed on While / When / Where / If-then ([EARS](https://alistairmavin.com/ears/)) | Kiro docs (no licence needed; ideas only) | Kiro: current docs |
| B. Given/When/Then only (spec-kit) | spec-kit's template has "**Given** [initial state], **When** [action], **Then** [expected outcome]" under each user story ([spec-template.md](https://github.com/github/spec-kit/blob/main/templates/spec-template.md)). Gherkin: Given sets the context, When is the event, Then an observable outcome ([Gherkin reference](https://cucumber.io/docs/gherkin/reference/)) | spec-kit: MIT | Pushed 2026-12-24 |
| C. Both, one form per criterion | Given/When/Then for what a person does and sees; EARS for rules that always hold or for errors (Ubiquitous "The <system> shall", Unwanted "If <trigger>, then the <system> shall") ([EARS](https://alistairmavin.com/ears/)) | - | - |

## Findings

- **Superpowers' design doc has no criteria.** `superpowers:brainstorming` (7.0.2) writes intent and the why, goals and
  non-goals, constraints, approaches, what was decided and what is left to the builder, to
  `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md`. Its file location can be overridden by the person, and it
  has no fixed headings to keep (`skills/brainstorming/SKILL.md`, "The Written Design", read 2026-12-30). So our
  sections can be added under the doc's own headings with nothing of it changed.
- **EARS has a fixed form a script can match.** The generic template is "While <optional pre-condition>, when
  <optional trigger>, the <system name> shall <system response>". Its rules: zero or many preconditions, zero or one
  trigger, one system name, one or many responses ([EARS](https://alistairmavin.com/ears/), seen 2026-12-30).
- **Kiro gives a reason for EARS:** "each requirement can be directly translated into test cases", and requirements
  can be "tracked through implementation" ([Kiro, feature specs](https://kiro.dev/docs/specs/feature-specs/), seen
  2026-12-30). Its pages show no numbering for criteria and no cross-reference from `design.md` or `tasks.md` by
  number ([Kiro, requirements first](https://kiro.dev/docs/specs/feature-specs/requirements-first/), seen 2026-12-30).
- **Gherkin wants observable outcomes.** Then is "an expected outcome, or result", which "should be on an observable
  output". When should not assume a technology or user interface. And and But continue a Given or a Then
  ([Gherkin reference](https://cucumber.io/docs/gherkin/reference/), seen 2026-12-30).
- **spec-kit numbers what it checks:** `FR-001` for functional requirements and `SC-001` for measurable outcomes. It
  numbers its acceptance scenarios 1, 2, ... under each story, and puts edge cases in a section of their own. It marks
  an unclear point inline as `[NEEDS CLARIFICATION: ...]`, and puts reasonable defaults it chose under Assumptions
  ([spec-template.md](https://github.com/github/spec-kit/blob/main/templates/spec-template.md), read 2026-12-30 through
  the GitHub API; licence MIT).
- **Our own ids:** a requirement keeps the id its source gave it, and Buildstrata writes `requirements R1` wherever
  it could be read as a question id (ADR 0044). `requirements-lifecycle` (generated) gives a requirement with no id
  the next free `REQ-<n>`, and puts the id in the branch, the spec, every issue and the PR title.
- **What already checks a spec in a generated project:** the `spec-shape-reviewer` agent (`agents/catalog.yaml`)
  checks for numbered, testable acceptance criteria; list views (empty, loading, error, many items); permissions per
  role; copy and every state. It lists gaps as questions. The `acceptance-criteria-tracer` agent maps each numbered
  criterion to the test that proves it.

## Not verified

- Whether non-engineers find EARS or Given/When/Then easier to approve. No source here measures it; option C rests
  on the use each source shows (scenarios for behaviour, EARS for rules and errors).
- Kiro's design-first page was not read; it may number criteria. Nothing here depends on it.

## Recommendation

**C: both forms, one per criterion, each with an id.**

- **Forms.** A criterion that describes something a person does and sees is Given/When/Then. That is most of a web or
  mobile feature, and the form the approvers read most easily. A rule that always holds, or an error, is one EARS
  sentence (`The system shall ...`, `If ..., then the system shall ...`, `While ..., when ..., the system shall ...`).
  That suits API features and rules better than an invented Given.
- **Ids.** Each criterion is `AC-<n>` (AC-1, AC-2, ...) inside its spec. The spec names its requirement once (its
  source id, or `REQ-<n>`, as ADR 0044 and `requirements-lifecycle` say). So `AC-3` is unique within a feature, and
  a plan, a verification note or a test says `AC-3` and the spec's path. An approved criterion is never renumbered:
  a new one takes the next number, and a dropped one stays as `AC-n (dropped: why)`.
- **Sections.** Three are always there:
  - Requirement: the id, and its text copied exactly.
  - Acceptance criteria.
  - Roles: who uses it and what each may do, or "one role".

  Three are there only when the spec's `Touches:` line says so:
  - States: empty, loading, error, many items (UI).
  - Copy: exact text (UI).
  - Eval plan: inputs, the bar to pass, how it is scored (AI).

  Compliance is always there, and may say "none".

  The script reads the `Touches:` line (any of UI, API, data, AI). Gray areas stay as `Open:` lines for `discuss`
  (spec-kit's NEEDS CLARIFICATION idea), and a spec with any left is not ready for approval.

**Runner-up: A, EARS only.** It is the most uniform for a script, and Kiro uses it. It lost on the readers: a person
approving a screen flow reads Given/When/Then more naturally, and spec-kit and Gherkin both use it for user scenarios.
**B (Given/When/Then only)** lost on rules and API behaviour, where a Given has to be made up.
