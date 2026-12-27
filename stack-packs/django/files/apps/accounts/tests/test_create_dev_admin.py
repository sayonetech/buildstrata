import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import override_settings


@override_settings(DEBUG=False)
def test_it_refuses_without_debug() -> None:
    with pytest.raises(CommandError, match="DEBUG"):
        call_command("create_dev_admin")


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_it_needs_both_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEV_ADMIN_PASSWORD", raising=False)
    monkeypatch.setenv("DEV_ADMIN_EMAIL", "admin@example.com")
    with pytest.raises(CommandError, match="DEV_ADMIN_PASSWORD"):
        call_command("create_dev_admin")


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_it_creates_the_admin_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEV_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("DEV_ADMIN_PASSWORD", "a-long-local-password")
    call_command("create_dev_admin")
    call_command("create_dev_admin")
    user = get_user_model().objects.get()
    assert user.is_superuser
    assert user.check_password("a-long-local-password")
