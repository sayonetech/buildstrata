from django.apps import AppConfig


class CommonConfig(AppConfig):
    """What every app shares: health probes, request ids, the API error format, the API docs page."""

    name = "apps.common"
