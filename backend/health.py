"""Health probes keep process availability separate from workspace readiness."""
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .db import engine
from .storage import storage_status

router = APIRouter(prefix="/api/v1/health", tags=["health"])
root = Path(__file__).resolve().parents[1]
config = Config(str(root / "backend" / "alembic.ini"))
required_revision = ScriptDirectory.from_config(config).get_current_head()


@router.get("/live")
def live():
    return {"status": "alive"}


@router.get("/ready")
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
    return JSONResponse(
        {"status": "ready" if healthy else "unavailable",
         "checks": {"database": database, "frontend": frontend, "storage": storage}},
        status_code=200 if healthy else 503,
        headers={"Cache-Control": "no-store"},
    )
