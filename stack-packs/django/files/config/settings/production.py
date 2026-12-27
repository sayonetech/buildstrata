"""Servers: config.settings.production (wsgi.py, asgi.py, the Docker image). Stops at startup when a required
variable is missing.

https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/
"""

from django.utils.csp import CSP

from .base import *  # noqa: F403
from .base import MIDDLEWARE, env, smtp_mailer

DEBUG = False
# Required: environ raises ImproperlyConfigured naming the variable when one is unset.
SECRET_KEY = env("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]", *env.list("DJANGO_ALLOWED_HOSTS")]
DATABASES = {"default": env.db("DATABASE_URL")}
MAILERS = {"default": smtp_mailer(tls=True)}  # SMTP_HOST required; STARTTLS unless SMTP_USE_TLS=false

# HTTPS: the load balancer ends TLS and says so in X-Forwarded-Proto. The health checks call over plain HTTP.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_REDIRECT_EXEMPT = [r"^healthz$", r"^readyz$"]
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False  # preloading is hard to undo: turn it on by choice, then drop the silenced check
SILENCED_SYSTEM_CHECKS = ["security.W021"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"

# Content Security Policy, Django's own (6.0+). The API docs page widens it for itself (apps.common.views).
# https://docs.djangoproject.com/en/6.1/ref/csp/
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.NONE],
    "form-action": [CSP.SELF],
}
MIDDLEWARE = [*MIDDLEWARE, "django.middleware.csp.ContentSecurityPolicyMiddleware"]
