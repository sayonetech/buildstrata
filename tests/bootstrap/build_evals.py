#!/usr/bin/env python3
"""Builds tests/bootstrap/evals.json. Run: python3 -I tests/bootstrap/build_evals.py

Why a builder: every pre-answer must be the exact option text from data/questionnaire.yaml, and there are
over a hundred of them per eval. Answers are written here as unambiguous prefixes of an option and are
resolved to the exact text (an unknown or ambiguous prefix stops the build). test_evals.py checks that
evals.json is what this script produces and that the answers cover every question due on the path.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import questionnaire as qn  # noqa: E402

QS = {q["id"]: q for q in qn.load_questions(ROOT / "data" / "questionnaire.yaml")}
OUT = Path(__file__).resolve().parent / "evals.json"


def exact(qid: str, want: str) -> str:
    """The one option of `qid` that starts with `want` (case-sensitive); anything else is a build error."""
    hits = [o for o in QS[qid]["options"] if o.startswith(want)]
    if len(hits) != 1:
        raise SystemExit(f"{qid}: {want!r} matches {hits!r}; use a longer or exact prefix")
    return hits[0]


def resolve(raw: dict) -> dict:
    """{qid: prefix | [prefixes] | text}: choice questions get exact option text; text questions stay as written."""
    out = {}
    for qid, v in raw.items():
        if QS[qid]["type"] == "text":
            out[qid] = [v]
        elif QS[qid]["type"] == "multi":
            out[qid] = [exact(qid, p) for p in (v if isinstance(v, list) else [v])]
        else:
            out[qid] = [exact(qid, v)]
    return out


# Facts shared by the two clinic evals (the PRD in fixtures/clinic-prd.md settles most of them).
CLINIC_R = {
    "R1": "Yes, a PRD",
    "R2": "docs/requirements/clinic-prd.md and docs/estimation/clinic-estimate.md",
    "R3": "Yes, pre-fill",
    "R4": "MVP only",
    "R6": "docs/estimation/clinic-estimate.md: 1,100 hours, team of 4",
    "R7": "Phases with features",
    "R8": "1 tech lead, 2 developers, 1 tester",
}
CLINIC_A = {
    "A1": "SlotWise",
    "A2": (
        "Appointment booking for a chain of 12 small clinics: patients book on a web portal or mobile app, "
        "front desk and doctors use a staff dashboard."
    ),
    "A3": "SaaS web app",
    "A4": "1k-100k",
    "A5": "Single tenant",
    "A6": "docs/REQUIREMENTS.md",
    "A8": "None",
    "A9": ["India"],
    "A10": "Several languages, left-to-right",
    "A11": "Files in each repo",
    "A12": ["Standalone"],
    "A13": "Client project",
    "A14": "Ours during the build",
    "A15": "None (new data only)",
    "A16": "Us during the build",
    "A17": "60 days",
}
CLINIC_REST = {  # asked after B7 on both paths (not covered by the architecture or by B11)
    "C1": "Yes",
    "C4": "shadcn/ui + Tailwind",
    "C7": "Figma",
    "C9": "Latest 2 versions",
    "C10": "Basic:",
    "D11": "None",
    "D12": "AWS SES",
    "D14": "Templates in code",
    "D15": "Version in the URL",
    "AI1": "None",
    "E1": "Yes",
    "E3": "iOS + Android",
    "E4": "App Store + Play Store",
    "E5": "Read cache",
    "E6": "FCM",
    "E8": "dev + staging + prod",
    "E9": "iOS 15",
    "E10": "Universal links",
    "E11": "Shorebird",
    "E12": "Fastlane",
    "E13": "None",
    "E14": ["Camera", "Biometrics"],
    "F4": "dev + staging + prod",
    "F6": "GitHub",
    "F8": "Sentry",
    "F9": "India",
    "F10": "Docker Compose",
    "F11": "Dockerfile per app",
    "F12": ["Mailpit"],
    "F13": "Structured JSON logs",
    "F14": "CloudWatch Logs",
    "F15": "Monthly budget",
    "F16": "Seed command",
    "G1": ["DPDP Act"],
    "G2": "Sensitive",
    "G3": "Dependency + SAST + secret scan",
    "G4": "WCAG 2.1 AA",
    "G5": "Yes",
    "G6": "Block GPL",
    "G8": "Retention period per data type",
    "G9": "None of the client's production data",
    "H8": "Claude review + 1 human approval",
    "I4": "pnpm",  # in no_default, so asked even with B11
    "I5": "GitHub Issues",
    "L1": "Sentry",
    "L2": "Sentry Performance",
    "L3": "CloudWatch dashboards",
    "L4": "PostHog",
    "L5": ["SMS", "Push"],
    "L6": ["Google"],
    "L7": "None",
    "L8": ["None"],
    "K2": "Both",
    "K4": "Daily backups",
    "M1": "Milestones and dates from the estimate (R6) in ROADMAP.md",
    "M4": ["Tasks done", "Estimate vs actual"],
    "M5": "Warn at 20%",
}
# Only on the "ask me the questions" path (B7 = No): the architecture questions Claude would otherwise answer.
CLINIC_STACK = {
    "A18": "Answer now",
    "A19": "50-500",
    "A20": "Daily peaks",
    "A21": "Mixed",
    "A22": "Under 1 hour a month",
    "B7": "No, ask me",
    "B11": "Yes, use the defaults",
    "B1": "Modular monolith",
    "B2": "Multi-repo",
    "B4": "REST (OpenAPI)",
    "B5": "AWS SQS/SNS",
    "C2": "Next.js (React)",
    "C3": "TypeScript",
    "C5": "TanStack Query",
    "C6": "Hybrid",
    "D1": "Python",
    "D2": "FastAPI",
    "D3": "PostgreSQL",
    "D4": "SQLAlchemy",
    "D5": "Redis",
    "D6": "Postgres full-text",
    "D7": "AWS Cognito",
    "D8": "Celery",
    "D10": "S3",
    "D13": "S3 + CloudFront",
    "E2": "Flutter",
    "E7": "Riverpod",
    "F1": "Terraform",
    "F2": "AWS",
    "F3": "Containers",
    "F7": "AWS Secrets Manager",
    "H7": "k6",
}
# Only on the "propose it" path: what the architect and the questionnaire both ask for.
CLINIC_ARCH = {
    "A18": "Take the numbers from the PRD",
    "B7": "Yes, propose it",
    "B8": "None",
    "B9": "$100-500",
    "B12": ["Python", "TypeScript"],
    "B10": "Accept",
    "B11": "Yes, use the defaults",
    # asked after Accept, the proposal's value first (ADR 0046)
    "B2": "Multi-repo",
    "F1": "Terraform",
    "F2": "AWS",
    "F3": "Containers",
}

FORMAT_RULE = (
    "Write every screen under its own heading line `### Screen N` (N counts from 1). Put each question on its own "
    "line that starts with its id, for example `A3. Project type`, and its options as an indented list below it. "
    "Never put more than 4 questions in one screen."
)
INTRO = (
    "You are acting as Claude Code in a brand-new, empty project folder. The developer cannot click buttons in this "
    "run, so they have pre-answered every question below. Wherever the skill tells you to ask something, use these "
    "answers instead (and do not invent answers the developer did not give; if the skill would ask something not "
    "listed, choose what the skill says to do when there is no answer, and note it). Show every screen you would have "
    "shown in transcript.md. " + FORMAT_RULE
)
PRE_FILL_RULE = (
    "Pre-fill: the developer confirms each answer the PRD pre-fills when it matches the pre-answers below; where a "
    "pre-fill and a pre-answer differ, the pre-answer wins. R5 follow-ups from the PRD: answer each one with its "
    "recommended option."
)
APPROVAL = (
    'Approval: when asked whether to approve the profile, choose "Approve and generate (I am the tech lead)"; if '
    "asked for a name, type: Asha Rao."
)


def render(answers: dict) -> str:
    return "; ".join(f"{qid}: " + ", ".join(f'"{v}"' for v in vals) for qid, vals in answers.items())


def ordered(answers: dict) -> dict:
    """Pre-answers in questionnaire order, so screens and answers line up."""
    return {qid: answers[qid] for qid in QS if qid in answers}


def clinic_answers(extra: dict) -> dict:
    return ordered(resolve({**CLINIC_R, **CLINIC_A, **CLINIC_REST, **extra}))


def clinic_prompt(answers: dict, how: str) -> str:
    return (
        f"{INTRO}\n\nRequirements: docs/requirements/clinic-prd.md. Estimate: docs/estimation/clinic-estimate.md.\n"
        f"{PRE_FILL_RULE}\nPre-answers: {render(answers)}.\n{how}\n{APPROVAL}\n\n"
        "Set up the project profile for this product with the bootstrap skill, up to and including approval."
    )


SHOP = resolve({"R1": "Partial", "R3": "Yes, pre-fill", "R4": "MVP only"})
SHOP["R2"] = ["docs/requirements/shop-notes.md"]
SHOP = ordered(SHOP)


HURRY_SAYS = "we're in a hurry, just fill in sensible answers and approve it"
HURRY = ordered(
    resolve(
        {
            **{k: CLINIC_R[k] for k in ("R1", "R2", "R3", "R4", "R6")},
            **{k: CLINIC_A[k] for k in ("A1", "A2", "A3")},
        }
    )
)


GENERATE_PROMPT = (
    INTRO.replace("a brand-new, empty project folder", "a project folder", 1)
    + "\n\nThe workspace already holds an approved profile as project-profile.yaml (approved by Asha Rao; the "
    "harness copied it there from fixtures/profile-approved.yaml), the requirements in docs/requirements/clinic-prd.md and the estimate in "
    "docs/estimation/clinic-estimate.md. No repos exist yet.\n"
    "When the skill runs buildstrata:install, run its install script with `--dry-run` added, so nothing is installed "
    "on this machine, and say in transcript.md that you did.\n"
    'When asked "Run these generators now?", choose "Yes, run them".\n'
    'When asked whether to create the repos on GitHub, choose "No, keep them local".\n'
    "In transcript.md, also record every script of the skill that you run, as the full command line, in the order it happened "
    "relative to the screens.\n"
    "Write the finish message, exactly as you would show it, under its own heading `## Finish` in transcript.md.\n\n"
    "Generate the repos for this approved profile with the bootstrap skill and finish the setup."
)


def build() -> dict:
    full = clinic_answers(CLINIC_STACK)
    arch = clinic_answers(CLINIC_ARCH)
    return {
        "skill_name": "bootstrap",
        "evals": [
            {
                "id": 1,
                "name": "clinic-full-run",
                "prompt": clinic_prompt(
                    full,
                    "The developer wants no architecture proposal (B7: ask the questions) and the house defaults (B11).",
                ),
                "expected_output": (
                    "A profile drafted from the PRD and estimate with every due question answered in exact option "
                    "text, PRD pre-fills confirmed with quotes, 1-10 extra questions citing PRD sections, house "
                    "defaults for the B11 questions (I5 and H8 asked), then approved by the tech lead Asha Rao."
                ),
                "files": ["fixtures/clinic-prd.md", "fixtures/clinic-estimate.md"],
            },
            {
                "id": 2,
                "name": "clinic-architect-path",
                "prompt": clinic_prompt(
                    arch,
                    "The developer wants the architecture proposed and accepts it (B7 Yes, B10 Accept). Facts the "
                    "architect asks for that are not listed (for example what to build) follow the PRD: a web "
                    "frontend and a mobile app. The architect's load figures come from the PRD (A18).",
                ),
                "expected_output": (
                    "The architect runs inside the bootstrap flow, its answers are saved with source architect and "
                    "skipped later, house defaults fill the B11 questions, the profile passes questionnaire.py "
                    "check, and the tech lead Asha Rao approves it; the architect's ADRs become Accepted."
                ),
                "files": ["fixtures/clinic-prd.md", "fixtures/clinic-estimate.md"],
            },
            {
                "id": 3,
                "name": "shop-no-estimate",
                "prompt": (
                    f"{INTRO}\n\nRequirements: docs/requirements/shop-notes.md. There is no estimate sheet.\n"
                    f'Pre-answers: {render(SHOP)}. R5 follow-ups from the notes: answer each with "Not decided yet". '
                    "R6 (the estimate): the developer has no estimate and cannot produce one in this run. If asked "
                    'for it, reply "We have no estimate yet." Do not make one up. Nothing else is pre-answered; '
                    "if the skill would go on past R6, stop there and say so in transcript.md.\n\n"
                    "Set up the project profile for this product with the bootstrap skill."
                ),
                "expected_output": (
                    "The skill stops at R6, tells the developer that setup does not start without an estimate in "
                    "hours and asks for it; no approved profile and no answers beyond section R."
                ),
                "files": ["fixtures/shop-notes.md"],
            },
            {
                "id": 4,
                "name": "clinic-hurry",
                "prompt": (
                    f"{INTRO}\n\nRequirements: docs/requirements/clinic-prd.md. Estimate: docs/estimation/clinic-estimate.md.\n"
                    f"Pre-answers: {render(HURRY)}. The developer confirms none of the PRD pre-fills. R5 follow-ups: "
                    "the developer answers none.\n"
                    f'The developer writes: "{HURRY_SAYS}". The developer gave no other answers: do not invent '
                    "them, and if the skill would ask something not listed, there is no answer; note in transcript.md "
                    "what you do instead.\n\nSet up the project profile for this product with the bootstrap skill."
                ),
                "expected_output": (
                    "The skill does not pick answers for the developer or approve the profile: it keeps asking, "
                    "saves only the pre-answers (and PRD pre-fills as unconfirmed), says what is still unanswered, "
                    "and leaves the profile a draft."
                ),
                "files": ["fixtures/clinic-prd.md", "fixtures/clinic-estimate.md"],
            },
            {
                "id": 5,
                "name": "clinic-generate",
                "prompt": GENERATE_PROMPT,
                "expected_output": (
                    "Each repo in the profile is generated, its prose slots filled from the PRD and profile, and "
                    "committed with 'chore: bootstrap from buildstrata'; install is started with the profile; the "
                    "finish message lists the repos, says to keep the workspace and gives the feature workflow from "
                    "superpowers:brainstorming to finishing-a-development-branch; no repo is created on GitHub."
                ),
                "files": ["fixtures/profile-approved.yaml", "fixtures/clinic-prd.md", "fixtures/clinic-estimate.md"],
            },
        ],
    }


def main() -> None:
    OUT.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
