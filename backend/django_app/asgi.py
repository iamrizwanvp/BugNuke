"""Django owns migrated routes; existing API stays available during migration."""

import os
import re

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.django_app.settings")
from django.core.asgi import get_asgi_application
from backend.app import app as compatibility_api

django_application = get_asgi_application()
MIGRATED = {"/", "/api/v1/health/live", "/api/v1/health/ready"}


async def application(scope, receive, send):
    if scope["type"] == "http" and (
        scope.get("path") in MIGRATED
        or re.fullmatch(
            r"/api/v1/auth/[^/]+|/api/v1/organizations/[^/]+/projects|/api/v1/projects/[^/]+/(members|audit|environments|workspace)|/api/v1/projects/[^/]+/catalog(?:/.*)?|/api/v1/projects/[^/]+/suites/[^/]+/preview|/api/v1/projects/[^/]+/cases/[^/]+(?:/revisions)?|/api/v1/projects/[^/]+/manual-runs/[^/]+",
            scope.get("path", ""),
        )
    ):
        await django_application(scope, receive, send)
    else:
        await compatibility_api(scope, receive, send)
