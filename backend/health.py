"""Health probes keep process availability separate from workspace readiness."""
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from django.http import JsonResponse
from sqlalchemy.exc import SQLAlchemyError

from .db import engine
from .storage import storage_status

root = Path(__file__).resolve().parents[1]
config = Config(str(root / "backend" / "alembic.ini"))
required_revision = ScriptDirectory.from_config(config).get_current_head()


def live():
    return {"status": "alive"}


def ready():
    try:
        with engine.connect() as connection:
            current_revision = MigrationContext.configure(connection).get_current_revision()
        database = "ready" if current_revision == required_revision else "migration_required"
    except SQLAlchemyError:
        database = "unavailable"
    frontend = "ready" if (root / "frontend" / "out" / "index.html").is_file() else "build_required"
    storage = storage_status()
    healthy = database == frontend == storage == "ready"
    return JsonResponse(
        {"status": "ready" if healthy else "unavailable",
         "checks": {"database": database, "frontend": frontend, "storage": storage}},
        status=200 if healthy else 503,
        headers={"Cache-Control": "no-store"},
    )
