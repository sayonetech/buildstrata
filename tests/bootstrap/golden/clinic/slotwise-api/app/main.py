"""The app: `fastapi dev --entrypoint app.main:app` (development) and `fastapi run` (the image) load `app` below.

create_app builds it from the settings, so a test can build one with its own: `create_app(Settings(...))`.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter
from slowapi.middleware import SlowAPIASGIMiddleware
from slowapi.util import get_remote_address

from app import api, health, problems
from app.api.docs import SCHEMA, docs_router
from app.observability import HEADER, RequestIdMiddleware, configure_logging, init_sentry
from app.security import SecurityHeadersMiddleware
from app.settings import Settings, get_settings

TITLE = "SlotWise API"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)
    init_sentry(settings)
    app = FastAPI(
        title=TITLE,
        version="1.0.0",
        openapi_url=SCHEMA if settings.docs_enabled else None,
        docs_url=None,  # the Scalar page at /api/v1/docs replaces Swagger UI and ReDoc
        redoc_url=None,
    )

    # Per client address, every route but the probes (RATE_LIMIT). Behind a proxy, run with --forwarded-allow-ips
    # so the address is the client's, not the proxy's.
    limiter = Limiter(
        key_func=get_remote_address,
        default_limits=[settings.rate_limit],
        storage_uri=settings.rate_limit_storage_url,
        headers_enabled=True,
    )
    limiter.exempt(health.healthz)
    limiter.exempt(health.readyz)
    app.state.limiter = limiter
    problems.install(app)

    # The last added runs first: the request id wraps everything, so every answer and log line has it.
    app.add_middleware(SlowAPIASGIMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[HEADER],
    )
    app.add_middleware(SecurityHeadersMiddleware, hsts=not settings.local)
    app.add_middleware(RequestIdMiddleware)

    app.include_router(health.router)
    app.include_router(api.router)
    if settings.docs_enabled:
        app.include_router(docs_router(TITLE))
    return app


app = create_app()
