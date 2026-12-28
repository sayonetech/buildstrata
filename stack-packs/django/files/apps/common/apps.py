import logging
import os
import sys

from django.apps import AppConfig
from django.conf import settings

logger = logging.getLogger(__name__)


class CommonConfig(AppConfig):
    """What every app shares: health probes, request ids, the API error format, the API docs page."""

    name = "apps.common"

    def ready(self) -> None:
        # Development only (config.settings.local): tests set no DATABASE_URL on purpose, a server requires it.
        # runserver's file watcher is a second process that serves nothing: only the server says it.
        watcher = "runserver" in sys.argv and "--noreload" not in sys.argv and os.environ.get("RUN_MAIN") != "true"
        if getattr(settings, "WARN_DATABASE_FALLBACK", False) and not watcher:
            logger.warning(
                "DATABASE_URL is not set, so the app uses %s. Set it to use another database.",
                settings.DATABASES["default"]["NAME"],
            )
