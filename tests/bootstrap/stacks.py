"""Answers that fit a backend framework, for tests that switch D2 on the approved fixture (ADR 0014: an option
that does not fit the earlier answers fails `questionnaire.py check`)."""

# D2 -> D1, D4, D8 that fit it (data/questionnaire.yaml option_if)
FITS = {
    "Django": ("Python", "Django ORM", "Celery + Beat"),
    "FastAPI": ("Python", "SQLAlchemy", "Celery + Beat"),
    "Express / Fastify": ("TypeScript (Node)", "Prisma", "BullMQ"),
    "NestJS": ("TypeScript (Node)", "Prisma", "BullMQ"),
    "Next.js (full-stack)": ("TypeScript (Node)", "Prisma", "BullMQ"),
    "Gin / Echo / chi": ("Go", "sqlc", "River (Go)"),
    "Axum": ("Rust", "SQLx / SeaORM", "apalis (Rust)"),
    "Spring Boot": ("Java", "JPA / Hibernate", "Quartz / JobRunr (Java)"),
    "Ruby on Rails": ("Ruby", "Active Record", "Solid Queue / Sidekiq (Ruby)"),
    "Laravel": ("PHP", "Eloquent", "Laravel queues"),
    "ASP.NET Core": ("C#", "EF Core", "Hangfire (.NET)"),
}


def fit_backend(answers: dict, d2: str) -> None:
    """Set D2 and make D1, D4 and D8 fit it, keeping each answer's other keys (source, ...)."""
    d1, d4, d8 = FITS[d2]
    for qid, value in (("D1", d1), ("D2", d2), ("D4", d4), ("D8", d8)):
        if isinstance(answers.get(qid), dict):
            answers[qid]["value"] = value
        else:
            answers[qid] = {"value": value, "source": "user"}
    # D18 (Django admin, ADR 0036) is asked only for Django: answered with its default there, gone elsewhere.
    if d2 == "Django":
        answers.setdefault("D18", {"value": "No", "source": "user"})
    else:
        answers.pop("D18", None)
