# Build stage: the dependencies and the app. Only the virtualenv and the app go on to the image.
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS build
COPY --from=ghcr.io/astral-sh/uv:0.14@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0

# Dependencies first, so a code change does not install them again.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY . .

# Run stage: no uv, no build cache, a user that cannot write the app.
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
WORKDIR /app
RUN useradd --system --uid 10001 app
COPY --from=build /app /app
USER app
# The image needs DATABASE_URL at run time (app/settings.py stops without it): never bake it in.
ENV APP_ENV=production PYTHONUNBUFFERED=1 PORT=8000
EXPOSE 8000
HEALTHCHECK CMD ["/app/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]
# fastapi run listens on 0.0.0.0:$PORT. Migrations are a release step: /app/.venv/bin/alembic upgrade head
CMD ["/app/.venv/bin/fastapi", "run", "--entrypoint", "app.main:app"]
