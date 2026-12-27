"""Settings modules: local (development), test (pytest) and production (servers), each built on base.

Name one of them: manage.py commands take --settings=config.settings.local, pytest.ini names config.settings.test,
and the WSGI / ASGI entry points and the Docker image use config.settings.production.
"""

import os

from django.core.exceptions import ImproperlyConfigured

if os.environ.get("DJANGO_SETTINGS_MODULE") == "config.settings":
    raise ImproperlyConfigured(
        "config.settings is a package: use --settings=config.settings.local (development) or set "
        "DJANGO_SETTINGS_MODULE to config.settings.local, config.settings.test or config.settings.production."
    )
