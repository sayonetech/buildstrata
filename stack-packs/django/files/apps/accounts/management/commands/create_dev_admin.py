"""`manage.py create_dev_admin`: an admin user for development, from DEV_ADMIN_EMAIL and DEV_ADMIN_PASSWORD.

Refuses unless DEBUG is on, so it never runs on a server. Safe to run twice: an existing user is left as it is.
"""

import os
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the development admin user from DEV_ADMIN_EMAIL and DEV_ADMIN_PASSWORD (DEBUG only)."

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("create_dev_admin runs only with DEBUG on (config.settings.local).")
        email = os.environ.get("DEV_ADMIN_EMAIL", "")
        password = os.environ.get("DEV_ADMIN_PASSWORD", "")
        if not (email and password):
            raise CommandError("Set DEV_ADMIN_EMAIL and DEV_ADMIN_PASSWORD (see .env.example).")
        users = get_user_model()
        if users.objects.filter(username=email).exists():
            self.stdout.write(f"{email} exists already: left as it is.")
            return
        users.objects.create_superuser(username=email, email=email, password=password)
        self.stdout.write(self.style.SUCCESS(f"Created the admin user {email}."))
