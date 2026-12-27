from unittest import mock

from django.test import override_settings

from apps.common.management.commands.runserver import Command


@override_settings(PORT=8123)
def test_runserver_listens_on_the_port_setting() -> None:
    command = Command()
    with mock.patch("django.core.management.commands.runserver.Command.handle") as handle:
        command.handle(addrport="")
    assert command.default_port == "8123"
    handle.assert_called_once()
