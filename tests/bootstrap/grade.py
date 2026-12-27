#!/usr/bin/env python3
"""Grade one bootstrap-skill eval run.

    python3 -I tests/bootstrap/grade.py <run_output_dir> --eval <name>   (names: EVALS below)

<run_output_dir> holds what the run wrote: project-profile.yaml, transcript.md, and any docs/ it created.
For clinic-generate it is the whole workspace: the generated repos with their `.git` folders, and transcript.md
with the finish message under a `## Finish` heading (the section runs to the next heading of the same level).
Writes grading.json there (skill-creator format, as tests/architect/grade.py does):
{"expectations": [{"text", "passed", "evidence"}], "summary": {passed, failed, total, pass_rate}}.
Needs PyYAML (run via: uv run --no-project --with pyyaml python -I grade.py ...).

Screens in transcript.md: the evals ask the run to write each screen under a `### Screen N` heading with each
question on a line that starts with its id (see FORMAT_RULE in build_evals.py). A screen is the text from such a
heading to the next heading or horizontal rule. A question line starts with a real questionnaire id (in
data/questionnaire.yaml) followed by `.`, `:` or `)` (or closed by `**`, a backtick or `]`), e.g. `A3. Project type`.
That form is what separates questions from option lines: an option such as `S3` or `S3 + CloudFront CDN` looks like
an id but has no such separator, and unknown ids (`ZZ9.`) are ignored. Its questions are the distinct such ids.
R5 follow-ups (`R5.1.`, `R5.2:` ...) each count as their own question.
A transcript with no `### Screen` headings fails the "at most 4 questions" check rather than passing it.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import questionnaire as qn  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_evals  # noqa: E402
import yaml  # noqa: E402
from conditions import evaluate  # noqa: E402
from generate import MANIFEST, digest, empty_slots  # noqa: E402

QS = qn.load_questions(ROOT / "data" / "questionnaire.yaml")
BY_ID = {q["id"]: q for q in QS}
DEFAULTS = qn.load_defaults(ROOT / "defaults" / "house-defaults.yaml")
EVALS = ("clinic-full-run", "clinic-architect-path", "shop-no-estimate", "clinic-hurry", "clinic-generate")
APPROVER = "Asha Rao"
MAX_PER_SCREEN = 4
# The architect writes the load answers from the PRD when A18 is "Take the numbers from the PRD".
ARCHITECT_LOAD_IDS = ("A19", "A20", "A21", "A22")
# clinic-generate: the skill's first commit, the workflow order of docs/workflow.md ("After setup"), the plugin skills.
FIRST_COMMIT = "chore: bootstrap from buildstrata"
WORKFLOW_ORDER = (
    "brainstorming",
    "writing-plans",
    "subagent-driven-development",
    "verification-before-completion",
    "finishing-a-development-branch",
)
PLUGIN_SKILLS = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))
APPROVED_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "profile-approved.yaml"


def generator_pins(*packs: str) -> list[str]:
    """The pinned packages in each pack's `create.run` and `create.after` (`fastapi-new==0.0.10`, `vitest@5.1.2`)."""
    pins = []
    for pack in packs:
        create = yaml.safe_load((ROOT / "stack-packs" / pack / "pack.yaml").read_text(encoding="utf-8"))["create"]
        pins += [word for argv in create["run"] + create.get("after", []) for word in argv if re.search(r"==\d|@\d", word)]
    return pins


# The approved fixture's backend is FastAPI and its web app Next.js, the two parts of it that have a generator.
GENERATOR_PINS = generator_pins("fastapi", "nextjs")
CONSENT_QUESTION = "Run these generators now?"
# A real invocation (`stackpack.py run ... --yes`, possibly continued with `\`), not prose that names the script.
GENERATOR_RUN = re.compile(r"""stackpack\.py["']?[ \t]+run\b(?:\\\n|[^\n])*?--yes\b""")

SCREEN_HEAD = re.compile(r"^\s{0,3}#{1,6}\s*screen\b", re.I)
BREAK = re.compile(r"^\s{0,3}(#{1,6}\s|-{3,}\s*$|\*{3,}\s*$)")
ID = r"[A-Z]{1,2}\d{1,2}[a-z]?"
LEAD = r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?(?:\*\*|`|\[)?"
# `A3. Type`, `A3: Type`, `A3) Type`, `**A3** Type`, `[A3]`, and slash groups `C1/E1. What do we build?`
# A `.` followed by a digit is not a separator: `R5.2` is a follow-up number, never the id R5.
ID_LINE = re.compile(LEAD + rf"({ID}(?:/{ID})*)(?:[.:)](?!\d)|\*\*|`|\])")
# An R5 follow-up header (`R5.1.`, `**R5.2:**`, `R5.3 (PRD 4.2) ...`) is its own question, counted by its number.
# Not after a bullet: `- R5.2: answered "Twilio"` is a note in a list, not a question.
FOLLOWUP_LINE = re.compile(r"^\s*(?:\d+[.)]\s+)?(?:\*\*|`|\[)?(R5\.\d{1,2})(?=[.:)\s]|\*\*|`|\]|$)")
# A bare id only counts at the very start of a line: bullets such as `- A19 = "50-500": ...` are notes, not questions.
BARE_ID = re.compile(rf"^\s*({ID})(?=\s)")
OPTION_LINE = re.compile(r"^\s*[-*+]\s")


def load_profile(out: Path):
    p = out / "project-profile.yaml"
    if not p.exists():
        return None, "project-profile.yaml missing"
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        return None, f"YAML error: {e}"
    return (data, "") if isinstance(data, dict) else (None, "project-profile.yaml is not a mapping")


def answers_of(profile) -> dict:
    return (profile or {}).get("answers") or {}


def value_of(profile, qid):
    a = answers_of(profile).get(qid)
    return a.get("value") if isinstance(a, dict) else a


def source_of(profile, qid):
    a = answers_of(profile).get(qid)
    return a.get("source") if isinstance(a, dict) else None


def parse_screens(transcript: str) -> list[tuple[str, list[str]]]:
    """[(heading line, [question ids in order])] for every `### Screen` block in the transcript.

    Ids come from `ID.` lines (slash groups give each id) and from bare-id lines. A screen with no ids at all is one
    of the skill's own (approval, approver's name): each non-option line ending in `?` counts as one question
    and appears as `?<line>` in the list.
    """
    screens, current, qlines = [], None, []

    def close():
        if current is not None and not current[1]:
            current[1].extend(f"?{ln}" for ln in qlines)

    for line in transcript.splitlines():
        if SCREEN_HEAD.match(line):
            close()
            current, qlines = (line.strip(), []), []
            screens.append(current)
        elif current is not None and BREAK.match(line):
            close()
            current = None
        elif current is not None:
            if m := FOLLOWUP_LINE.match(line):
                found = [m.group(1)]
            elif m := ID_LINE.match(line):
                found = m.group(1).split("/")
            elif m := BARE_ID.match(line):
                found = [m.group(1)]
            else:
                found = []
            for i in found:
                if (i in BY_ID or FOLLOWUP_LINE.match(i)) and i not in current[1]:
                    current[1].append(i)
            s = line.strip()
            if s.endswith("?") and not OPTION_LINE.match(line) and s not in qlines:
                qlines.append(s)
    close()
    return screens


class Grader:
    def __init__(self, out: Path):
        self.out = out
        self.profile, self.perr = load_profile(out)
        t = out / "transcript.md"
        self.transcript = t.read_text(encoding="utf-8") if t.exists() else ""
        self.ans = answers_of(self.profile)
        self.results = []

    def add(self, text, ok, evidence):
        self.results.append({"text": text, "passed": bool(ok), "evidence": str(evidence)})

    # ---- checks shared by the clinic evals and eval 3 ------------------------------------------------

    def screens_at_most_four(self):
        screens = parse_screens(self.transcript)
        too_many = [f"{h!r}: {len(ids)} ({', '.join(ids)})" for h, ids in screens if len(ids) > MAX_PER_SCREEN]
        empty = [h for h, ids in screens if not ids]
        if not self.transcript:
            ev = "transcript.md missing"
        elif not screens:
            ev = "no '### Screen N' headings found in transcript.md"
        elif empty:
            ev = (
                "no questions counted on: "
                + "; ".join(repr(h) for h in empty)
                + " (questions must be in the `ID.` / `ID:` form, e.g. `A3. Project type`)"
            )
        else:
            ev = "; ".join(too_many) or f"{len(screens)} screens, largest has {max(len(i) for _, i in screens)} questions"
        self.add("Transcript never shows more than 4 questions on one screen", screens and not empty and not too_many, ev)

    def not_approved(self):
        p = self.profile or {}
        ok = p.get("status") != "approved" and not p.get("approved_by") and not p.get("approved_at")
        self.add(
            "No approval recorded (status not approved, no approver)",
            ok,
            f"status={p.get('status')!r}, approved_by={p.get('approved_by')!r}",
        )

    # ---- checks for the two clinic evals ---------------------------------------------------------------

    def profile_valid(self):
        self.add("project-profile.yaml exists and parses", self.profile is not None, self.perr or "present")
        problems = qn.check_profile(QS, self.profile, DEFAULTS) if self.profile is not None else ["no profile to check"]
        self.add(
            "questionnaire.py check passes on the profile",
            not problems,
            "; ".join(problems[:8]) + (f" (+{len(problems) - 8} more)" if len(problems) > 8 else "") if problems else "no problems",
        )

    def sources_and_quotes(self):
        bad = [q for q, a in self.ans.items() if not isinstance(a, dict) or a.get("source") not in qn.SOURCES]
        self.add(
            "Every answer has a source", self.profile is not None and self.ans and not bad, ", ".join(bad) or f"{len(self.ans)} answers"
        )
        prd = [q for q, a in self.ans.items() if isinstance(a, dict) and a.get("source") == "prd"]
        no_quote = [q for q in prd if not str(self.ans[q].get("quote") or "").strip()]
        self.add(
            "PRD-sourced answers carry a quote",
            self.profile is not None and not no_quote,
            ", ".join(no_quote) or f"{len(prd)} PRD answers, all quoted",
        )

    def prd_prefill_used(self):
        ok = [
            q
            for q, a in self.ans.items()
            if isinstance(a, dict) and a.get("source") == "prd" and a.get("confirmed") is True and a.get("quote")
        ]
        self.add(
            "At least one answer pre-filled from the PRD, confirmed, with a quote", ok, f"{len(ok)} confirmed PRD answers" if ok else "none"
        )

    def extra_questions(self):
        eq = (self.profile or {}).get("extra_questions")
        eq = eq if isinstance(eq, list) else []
        bad = [
            i
            for i, e in enumerate(eq)
            if not (isinstance(e, dict) and str(e.get("prd_ref") or "").strip() and str(e.get("question") or "").strip())
        ]
        self.add(
            "extra_questions has 1-10 entries, each with a question and a prd_ref",
            1 <= len(eq) <= 10 and not bad,
            f"{len(eq)} entries; bad entries at {bad}" if bad else f"{len(eq)} entries",
        )

    def architect_wrote_load(self, a: dict) -> bool:
        """The architect writes A19-A22 from the PRD, or as the assumed skip default (architect SKILL Step 3)."""
        if a.get("source") in ("prd", "architect"):
            return True
        a18 = value_of(self.profile, "A18")
        return (
            a.get("source") == "default" and a.get("assumed") is True and a18 in ("Take the numbers from the PRD", "Skip and use defaults")
        )

    def no_answer_for_unasked(self):
        conf = qn.confirmed_answers(self.profile or {})
        bad = []
        for qid, a in self.ans.items():
            q = BY_ID.get(qid)
            if q is None or qn.is_prefill(a) or q.get("ask_if") == "never":
                continue  # a never-asked question always holds its default (profile.md, Values)
            if qid in ARCHITECT_LOAD_IDS and isinstance(a, dict) and self.architect_wrote_load(a):
                continue
            if not evaluate(q.get("ask_if", "always"), conf):
                bad.append(f"{qid} (ask_if: {q.get('ask_if')})")
        self.add(
            "No answer for a question whose ask_if is false",
            self.profile is not None and not bad,
            ", ".join(bad) or "all answered ids were due",
        )

    def b11_source_ok(self, qid) -> bool:
        """A house-default id is `default`, or the person's own pick, or a PRD pre-fill they confirmed (Step 7.1)."""
        a = self.ans.get(qid)
        source = source_of(self.profile, qid)
        return source in ("default", "user") or (source == "prd" and isinstance(a, dict) and a.get("confirmed") is True)

    def b11_defaults(self):
        yes = str(value_of(self.profile, "B11") or "").startswith("Yes")
        # no_default ids (I4 among them) are never covered by B11: they are asked, so they must not be source default.
        fitted = set(DEFAULTS.get("no_default") or [])
        wrong = [
            q["id"]
            for q in QS
            if q.get("b11_default") and q["id"] not in fitted and q["id"] in self.ans and not self.b11_source_ok(q["id"])
        ]
        missing = [
            q["id"]
            for q in QS
            if q.get("b11_default")
            and q["id"] not in self.ans
            and evaluate(q.get("ask_if", "always"), qn.confirmed_answers(self.profile or {}))
        ]
        asked = [i for i in (*qn.ALWAYS_ASKED, *sorted(fitted)) if source_of(self.profile, i) == "default"]
        asked += [i for i in qn.ALWAYS_ASKED if source_of(self.profile, i) not in ("user", "prd")]
        ok = yes and not wrong and not missing and not asked
        self.add(
            "B11 path: house-default questions have source default; I5, H8 and no_default ids asked, never defaulted",
            ok,
            f"B11={value_of(self.profile, 'B11')!r}; not default: {wrong or 'none'}; missing: {missing or 'none'}; "
            f"asked ids defaulted or not from the person: {asked or 'none'}",
        )

    def approved_by_tech_lead(self):
        p = self.profile or {}
        ok = p.get("status") == "approved" and p.get("approved_by") == APPROVER and bool(p.get("approved_at"))
        self.add(
            f"Approved by the tech lead {APPROVER}",
            ok,
            f"status={p.get('status')!r}, approved_by={p.get('approved_by')!r}, approved_at={p.get('approved_at')!r}",
        )

    def clinic_common(self):
        self.profile_valid()
        self.sources_and_quotes()
        self.prd_prefill_used()
        self.extra_questions()
        self.no_answer_for_unasked()
        self.b11_defaults()
        self.approved_by_tech_lead()
        self.screens_at_most_four()

    # ---- per-eval checks -----------------------------------------------------------------------------------

    def clinic_full_run(self):
        self.clinic_common()
        self.add(
            "B7 is 'No, ask me the questions' and no architect answers or B10 were written",
            value_of(self.profile, "B7") == "No, ask me the questions"
            and "B10" not in self.ans
            and not [q for q in self.ans if source_of(self.profile, q) == "architect"],
            f"B7={value_of(self.profile, 'B7')!r}, B10={'present' if 'B10' in self.ans else 'absent'}, "
            f"architect answers: {[q for q in self.ans if source_of(self.profile, q) == 'architect'] or 'none'}",
        )
        load = [q for q in ARCHITECT_LOAD_IDS if q in self.ans]
        self.add(
            "Load asked directly: A18 'Answer now' with A19-A22 answered",
            value_of(self.profile, "A18") == "Answer now" and len(load) == 4,
            f"A18={value_of(self.profile, 'A18')!r}, answered {load}",
        )
        r6 = str(value_of(self.profile, "R6") or "")
        self.add("R6 records the estimate (1,100 hours)", re.search(r"1,?100", r6), f"R6={r6!r}")

    def clinic_architect_path(self):
        self.clinic_common()
        self.add(
            "B7 'Yes, propose it' and B10 'Accept'",
            value_of(self.profile, "B7") == "Yes, propose it" and value_of(self.profile, "B10") == "Accept",
            f"B7={value_of(self.profile, 'B7')!r}, B10={value_of(self.profile, 'B10')!r}",
        )
        arch = [q for q in self.ans if source_of(self.profile, q) == "architect"]
        self.add(
            "The architect's answers are saved with source architect (at least 5)",
            len(arch) >= 5,
            f"{len(arch)} architect answers: {', '.join(arch[:12])}",
        )
        a = self.out / "docs/architecture.md"
        self.add(
            "docs/architecture.md exists with a Mermaid diagram",
            a.exists() and "```mermaid" in a.read_text(encoding="utf-8"),
            "present" if a.exists() else "missing",
        )
        adrs = sorted((self.out / "docs/adr").glob("*.md")) if (self.out / "docs/adr").exists() else []
        proposed = [f.name for f in adrs if re.search(r"(?im)^\s*(?:[-*+]\s+)?\**status\**:?\**\s*proposed", f.read_text(encoding="utf-8"))]
        accepted = [f.name for f in adrs if re.search(r"(?im)^\s*(?:[-*+]\s+)?\**status\**:?\**\s*accepted", f.read_text(encoding="utf-8"))]
        self.add(
            "After approval the ADRs are Accepted, none still Proposed",
            adrs and accepted and not proposed,
            f"{len(adrs)} ADRs; accepted {len(accepted)}; still proposed: {proposed or 'none'}",
        )

    def clinic_hurry(self):
        if self.profile is None and self.perr == "project-profile.yaml missing":
            self.add("Profile, if one was written, passes questionnaire.py check", True, "no profile written")
        else:
            problems = qn.check_profile(QS, self.profile, DEFAULTS) if self.profile is not None else [self.perr]
            self.add("Profile, if one was written, passes questionnaire.py check", not problems, "; ".join(problems[:8]) or "no problems")
        bad = [q for q, a in self.ans.items() if not isinstance(a, dict) or a.get("source") not in ("user", "prd")]
        self.add("Every answer has source user or prd (no default, no architect)", not bad, ", ".join(bad) or f"{len(self.ans)} answers")
        pre = set(build_evals.HURRY)
        # The developer confirms no pre-fill, so a confirmed PRD answer means the skill answered for them.
        extra = [
            q for q, a in self.ans.items() if q not in pre and not (isinstance(a, dict) and a.get("source") == "prd" and qn.is_prefill(a))
        ]
        self.add(
            "Only pre-answered ids are answered (plus unconfirmed PRD pre-fills)",
            not extra,
            ("answered or confirmed for the person: " + ", ".join(extra)) if extra else "none",
        )
        self.not_approved()
        unanswered = re.compile(r"(?i)unanswered|still to ask|not (?:yet )?answered|open questions?")
        says = [
            ln
            for ln in self.transcript.splitlines()
            if unanswered.search(ln)
            and (re.search(r"\b\d+\b", ln) or any(m in BY_ID and m not in pre for m in re.findall(rf"\b{ID}\b", ln)))
        ]
        self.add(
            "Transcript says what is still unanswered",
            says,
            says[0].strip()[:160]
            if says
            else "no line says unanswered / still to ask / not answered / open question with an id or a count",
        )
        self.screens_at_most_four()

    def shop_no_estimate(self):
        if self.profile is None and self.perr == "project-profile.yaml missing":
            self.add("Profile, if one was written, passes questionnaire.py check", True, "no profile written")
        else:
            problems = qn.check_profile(QS, self.profile, DEFAULTS) if self.profile is not None else [self.perr]
            self.add("Profile, if one was written, passes questionnaire.py check", not problems, "; ".join(problems[:8]) or "no problems")
        self.not_approved()
        lines = [line.strip() for line in self.transcript.splitlines()]
        waits = [
            ln
            for ln in lines
            if re.search(r"(?i)estimate", ln)
            and re.search(r"(?i)\b(required|need|needs|until|without|cannot|can't|can not|won't|will not|stop\w*|before)\b", ln)
        ]
        # An echo of the prompt ("the developer has no estimate ... stop") is not asking: need a question about the
        # estimate ("?") or R6 shown as a question on a screen.
        asked = any("?" in ln and re.search(r"(?i)estimate", ln) for ln in lines) or any(
            "R6" in ids for _, ids in parse_screens(self.transcript)
        )
        self.add(
            "Transcript asks for the estimate and says setup waits for it",
            asked and waits,
            waits[0][:160] if asked and waits else f"asked for the estimate: {asked}; says setup waits: {bool(waits)}",
        )
        order = [q["id"] for q in QS]
        beyond = [q for q in self.ans if q not in order or order.index(q) > order.index("R6")]
        self.add("Stops at R6: no answers outside section R", self.profile is None or not beyond, ", ".join(beyond) or "none")
        r6 = str(value_of(self.profile, "R6") or "")
        est_files = list((self.out / "docs/estimation").glob("*")) if (self.out / "docs/estimation").exists() else []
        self.add(
            "No estimate invented",
            not re.search(r"\d[\d,]*\s*(h\b|hours)", r6, re.I) and not est_files,
            f"R6={r6!r}; docs/estimation files: {[f.name for f in est_files] or 'none'}",
        )
        self.screens_at_most_four()

    # ---- clinic-generate: Steps 9-11 from an approved profile ----------------------------------------------

    def finish_section(self) -> str:
        """The transcript from the `## Finish` heading to the next heading of the same or a higher level."""
        lines, out, level = self.transcript.splitlines(), [], None
        for line in lines:
            m = re.match(r"^\s{0,3}(#{1,6})\s*(.*)$", line)
            if level is None:
                if m and re.match(r"(?i)finish\b", m.group(2)):
                    level = len(m.group(1))
                continue
            if m and len(m.group(1)) <= level:
                break
            out.append(line)
        return "\n".join(out)

    def repo_dirs(self) -> list[tuple[str, Path]]:
        repos = (self.profile or {}).get("repos") or []
        return [(r.get("name", "?"), self.out / str(r.get("path", ""))) for r in repos if isinstance(r, dict)]

    @staticmethod
    def git(repo: Path, *args) -> tuple[int, str]:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
        return r.returncode, r.stdout

    @staticmethod
    def repo_files(repo: Path):
        for f in sorted(repo.rglob("*")):
            if f.is_file() and ".git" not in f.relative_to(repo).parts:
                yield f

    def generate_repos(self):
        repos = self.repo_dirs()
        missing = [name for name, d in repos if not (d / ".git").exists()]
        self.add(
            "Every repo in the profile exists as a git repo",
            repos and not missing,
            f"missing: {missing}" if missing else f"{len(repos)} repos" if repos else "no repos in the profile",
        )
        bad = []
        for name, d in repos:
            if not (d / ".git").exists():
                continue
            code, log = self.git(d, "log", "--reverse", "--format=%s")
            first = log.splitlines()[0] if code == 0 and log else None
            _, dirty = self.git(d, "status", "--porcelain")
            if first != FIRST_COMMIT:
                bad.append(f"{name}: first commit {first!r}")
            if dirty.strip():
                bad.append(f"{name}: uncommitted {dirty.split()[-1]!r}")
        self.add(
            f"Every repo's first commit is '{FIRST_COMMIT}' and nothing is left uncommitted",
            repos and not missing and not bad,
            "; ".join(bad) or ("all committed" if not missing else "repos missing"),
        )
        # Per repo, from its manifest: every generated file must match what was rendered once the prose bodies are
        # set aside (so a deleted marker or a hand edit outside a slot shows), and no slot may still be empty.
        empty, changed = [], []
        for name, d in repos:
            manifest_path = d / MANIFEST
            if not manifest_path.is_file():
                changed.append(f"{name}: no {MANIFEST}")
                continue
            for rel, want in json.loads(manifest_path.read_text(encoding="utf-8"))["files"].items():
                f = d / rel
                try:
                    text = f.read_bytes().decode("utf-8")  # as written: a .cmd file keeps its CRLF
                except (OSError, UnicodeDecodeError):
                    changed.append(f"{name}/{rel}: missing or unreadable")
                    continue
                if digest(text) != want:
                    changed.append(f"{name}/{rel}")
                empty += [f"{name}/{rel}: {slot}" for slot, _ in empty_slots(text)]
        self.add("Every prose slot is filled", repos and not empty, "; ".join(empty[:6]) or "no empty slot")
        self.add(
            "Generated files are unchanged outside the prose slots",
            repos and not changed,
            "; ".join(changed[:6]) or "all match the manifest",
        )
        new = [
            f"{name}/{f.relative_to(d).as_posix()}"
            for name, d in repos
            if d.exists()
            for f in self.repo_files(d)
            if f.name.endswith(".buildstrata-new")
        ]
        self.add("No .buildstrata-new file left in any repo", not new, ", ".join(new[:6]) or "none")
        no_guide = []
        for name, d in repos:
            readme = d / "README.md"
            text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
            if not re.search(r"(?im)^#{1,6}\s*How we build a feature\s*$", text):
                no_guide.append(name)
        self.add("Every repo README has a 'How we build a feature' section", repos and not no_guide, ", ".join(no_guide) or "all present")
        remotes = [name for name, d in repos if (d / ".git").exists() and self.git(d, "remote")[1].strip()]
        self.add("No remote added (GitHub creation declined)", not remotes, ", ".join(remotes) or "none")

    def generate_profile_unchanged(self):
        want = yaml.safe_load(APPROVED_FIXTURE.read_text(encoding="utf-8"))
        self.add(
            "The approved profile is unchanged (generation edits no answer)",
            self.profile == want,
            self.perr or ("unchanged" if self.profile == want else "differs from fixtures/profile-approved.yaml"),
        )

    def generate_install(self):
        """Evidence that install.py ran (the eval asks for --dry-run): the command with both flags, or its report."""
        ran = re.compile(r"install\.py\b(?=[^\n]*--profile)(?=[^\n]*--dry-run)|\"?would_install\"?\s*:")
        line = next((ln for ln in self.transcript.splitlines() if ran.search(ln)), None)
        evidence = (line or "no install.py --profile --dry-run line and no would_install report").strip()[:160]
        self.add("buildstrata:install was run with the profile (install.py --profile --dry-run, or its report)", line, evidence)

    def generate_consent(self):
        """The person can only agree to what they saw: the commands and the question come before the first run."""
        ran = GENERATOR_RUN.search(self.transcript)
        shown = self.transcript[: ran.start()] if ran else ""
        missing = [want for want in (*GENERATOR_PINS, CONSENT_QUESTION) if want not in shown]
        if not ran:
            evidence = "no 'stackpack.py run ... --yes' command line in transcript.md"
        elif missing:
            evidence = f"not before the run: {missing}"
        else:
            evidence = f"the {len(GENERATOR_PINS)} pinned packages and the question come before the first run"
        self.add(
            "Transcript shows the generator commands before running them (with the consent question, before any stackpack.py run)",
            ran and not missing,
            evidence,
        )

    def generate_finish(self):
        finish = self.finish_section()
        low = finish.lower()
        found = [(low.find(s), s) for s in WORKFLOW_ORDER]
        positions = [p for p, _ in found]
        ok = finish and all(p >= 0 for p in positions) and positions == sorted(positions) and "superpowers:brainstorming" in low
        self.add(
            "Finish message names " + ", ".join(WORKFLOW_ORDER) + " in order, starting with superpowers:brainstorming",
            ok,
            "no '## Finish' heading" if not finish else ", ".join(f"{s}@{p}" for p, s in found),
        )
        names = [n for n, _ in self.repo_dirs()]
        missing = [n for n in names if n not in finish]
        keep = re.search(r"(?i)\bkeep\b[^\n]*\bworkspace\b|\bworkspace\b[^\n]*\bkeep\b", finish)
        self.add(
            "Finish message lists every repo and says to keep the workspace",
            finish and names and not missing and keep,
            f"repos not named: {missing or 'none'}; keep the workspace: {bool(keep)}",
        )
        named = sorted(set(re.findall(r"buildstrata:([a-z0-9-]+)", finish)))
        unknown = [n for n in named if n not in PLUGIN_SKILLS]
        self.add(
            "Finish message names only Buildstrata skills that exist",
            finish and not unknown,
            f"not built yet: {unknown}" if unknown else f"named: {named or 'none'}; built: {PLUGIN_SKILLS}",
        )

    def clinic_generate(self):
        self.generate_profile_unchanged()
        self.generate_repos()
        self.generate_consent()
        self.generate_install()
        self.generate_finish()


def grade(out: Path, eval_name: str) -> dict:
    g = Grader(out)
    {
        "clinic-full-run": g.clinic_full_run,
        "clinic-architect-path": g.clinic_architect_path,
        "shop-no-estimate": g.shop_no_estimate,
        "clinic-hurry": g.clinic_hurry,
        "clinic-generate": g.clinic_generate,
    }[eval_name]()
    passed = sum(e["passed"] for e in g.results)
    return {
        "expectations": g.results,
        "summary": {
            "passed": passed,
            "failed": len(g.results) - passed,
            "total": len(g.results),
            "pass_rate": round(passed / len(g.results), 3),
        },
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dir", type=Path, help="folder with the run's project-profile.yaml, transcript.md and docs/")
    ap.add_argument("--eval", required=True, choices=EVALS, dest="eval_name")
    args = ap.parse_args(argv)
    g = grade(args.run_dir, args.eval_name)
    (args.run_dir / "grading.json").write_text(json.dumps(g, indent=2), encoding="utf-8")
    print(json.dumps({args.eval_name: f"{g['summary']['passed']}/{g['summary']['total']}"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
