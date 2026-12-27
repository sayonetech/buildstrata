"""`manage.py runserver` with its default port from settings.PORT (the PORT variable, 8000 when unset), like
gunicorn in the Docker image. A port given on the command line still wins.
"""

from typing import Any

from django.conf import settings
from django.contrib.staticfiles.management.commands.runserver import Command as StaticfilesRunserver


class Command(StaticfilesRunserver):
    def handle(self, *args: Any, **options: Any) -> None:
        self.default_port = str(settings.PORT)
        super().handle(*args, **options)
