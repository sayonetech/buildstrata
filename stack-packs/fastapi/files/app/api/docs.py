"""The API reference: the OpenAPI 3.1 document FastAPI builds from the code (/api/v1/schema) and a Scalar page over
it (/api/v1/docs). On in development and tests; on a server only with API_DOCS_ENABLED=true.

The page loads Scalar from the jsDelivr CDN at a pinned version; change SCALAR together with scalar-fastapi.
https://github.com/scalar/scalar/tree/main/integrations/fastapi
"""

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from scalar_fastapi import get_scalar_api_reference

SCHEMA = "/api/v1/schema"
SCALAR = "https://cdn.jsdelivr.net/npm/@scalar/api-reference@1.89.0"
# Scalar runs scripts and styles from the CDN and its fonts: this page alone widens the policy of app/security.py.
CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.scalar.com; "
    "font-src 'self' https://fonts.scalar.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"
)


def docs_router(title: str) -> APIRouter:
    router = APIRouter(prefix="/api/v1", include_in_schema=False)

    @router.get("/docs")
    def api_docs() -> HTMLResponse:
        page = get_scalar_api_reference(openapi_url=SCHEMA, title=title, scalar_js_url=SCALAR, telemetry=False)
        page.headers["Content-Security-Policy"] = CSP
        return page

    return router
