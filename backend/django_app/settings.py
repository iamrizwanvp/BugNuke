"""Django migration host. Existing schema remains under Alembic during transition."""

import os

SECRET_KEY = os.environ.get(
    "BUGNUKE_DJANGO_SECRET_KEY", "development-only-no-django-auth-enabled"
)
DEBUG = False
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
ROOT_URLCONF = "backend.django_app.urls"
INSTALLED_APPS = []
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware"]
DATABASES = {}
USE_TZ = True
DEFAULT_CHARSET = "utf-8"
APPEND_SLASH = False
