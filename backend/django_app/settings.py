"""Django migration host. Existing schema remains under Alembic during transition."""

import os

from sqlalchemy.engine import make_url
from backend.db import database_url

SECRET_KEY = os.environ.get(
    "BUGNUKE_DJANGO_SECRET_KEY", "development-only-no-django-auth-enabled"
)
DEBUG = False
_configured_hosts = [host.strip() for host in os.getenv("BUGNUKE_ALLOWED_HOSTS", "").split(",") if host.strip()]
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]", *_configured_hosts]
ROOT_URLCONF = "backend.django_app.urls"
INSTALLED_APPS = ["backend.django_app"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware"]
database = make_url(database_url())
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": database.database,
        "USER": database.username or "",
        "PASSWORD": database.password or "",
        "HOST": database.host or "",
        "PORT": database.port or "",
        "OPTIONS": {**database.query, "connect_timeout": 5},
    }
}
USE_TZ = True
DEFAULT_CHARSET = "utf-8"
APPEND_SLASH = False
