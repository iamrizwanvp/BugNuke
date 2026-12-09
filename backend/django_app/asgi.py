"""Django owns migrated routes; existing API stays available during migration."""

import os
from django.urls import resolve, Resolver404

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.django_app.settings")
from django.core.asgi import get_asgi_application
from backend.app import app as compatibility_api

django_application = get_asgi_application()


async def application(scope, receive, send):
    if scope["type"] == "http":
        try:
            resolve(scope["path"])
        except Resolver404:
            pass
        else:
            await django_application(scope, receive, send)
            return
    await compatibility_api(scope, receive, send)
