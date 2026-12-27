import pytest
from django.test import Client, override_settings


def test_the_schema_builds() -> None:
    response = Client().get("/api/v1/schema", {"format": "json"})
    assert response.status_code == 200
    assert response.json()["openapi"].startswith("3.1")


def test_the_docs_page_loads_the_pinned_scalar_with_its_hash() -> None:
    response = Client().get("/api/v1/docs")
    assert response.status_code == 200
    page = response.content.decode()
    assert 'data-url="/api/v1/schema?format=json"' in page
    assert "@scalar/api-reference@1.89.0/" in page
    assert 'integrity="sha384-' in page


@pytest.mark.parametrize("path", ["/api/v1/schema", "/api/v1/docs"])
def test_schema_and_docs_are_off_unless_enabled(path: str) -> None:
    with override_settings(API_DOCS_ENABLED=False):
        assert Client().get(path).status_code == 404
