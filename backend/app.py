"""Project-scoped workspace API with immutable case and observation history."""

import json
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .catalog import router as catalog_router, Reference, case_references
from .memory import router as memory_router, record_observation
from .results import case_view, run_view, results_query, steps
from .retests import router as retest_router, consume, environment_revision
from .defects import router as defect_router
from .evidence import router as evidence_router
from .leases import router as lease_router
from .execution import router as execution_router
from .runners import router as runner_router
from .db import engine
from .health import router as health_router
from .identity import (
    router as identity_router,
    project_access,
    set_scope,
    require_role,
    audit,
    digest,
    project_transaction,
)

app = FastAPI(title="BugNuke", version="0.1.0")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"]
)
site = Path(__file__).resolve().parents[1] / "frontend" / "out"
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]
Required = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]


@app.middleware("http")
async def local_writes(request: Request, call_next):
    if request.method in {"PUT", "POST", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse(
                {"detail": "Use the local BugNuke workspace to save changes."},
                status_code=403,
            )
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    details = [
        {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
        for e in error.errors()
    ]
    return JSONResponse({"detail": details}, status_code=422)


from .workspace_service import Case, Observation
from . import workspace_service


@app.get("/api/v1/projects/{project_id}/workspace")
def workspace(project_id: UUID, principal=Depends(project_access)):
    return workspace_service.workspace(project_id, principal)


@app.get("/api/v1/projects/{project_id}/cases/{case_id}/revisions")
def case_history(project_id: UUID, case_id: UUID, principal=Depends(project_access)):
    return workspace_service.case_history(project_id, case_id, principal)


@app.put("/api/v1/projects/{project_id}/cases/{case_id}")
def save_case(
    project_id: UUID, case_id: UUID, case: Case, principal=Depends(project_access)
):
    return workspace_service.save_case(project_id, case_id, case, principal)


@app.put("/api/v1/projects/{project_id}/manual-runs/{run_id}")
def record_run(
    project_id: UUID,
    run_id: UUID,
    result: Observation,
    principal=Depends(project_access),
):
    return workspace_service.record_run(project_id, run_id, result, principal)


@app.get("/", response_class=HTMLResponse)
def index():
    if not (site / "index.html").exists():
        raise HTTPException(503, "Build the frontend with npm run build in frontend/.")
    html = (site / "index.html").read_text()
    return HTMLResponse(
        html.replace("<head>", '<head><meta name="bugnuke-api" content="/api/v1">', 1),
        headers={"Cache-Control": "no-store"},
    )


app.include_router(health_router)
app.include_router(identity_router)
app.include_router(catalog_router)
app.include_router(memory_router)
app.include_router(retest_router)
app.include_router(defect_router)
app.include_router(evidence_router)
app.include_router(runner_router)
app.include_router(execution_router)
app.include_router(lease_router)


app.mount("/", StaticFiles(directory=site, check_dir=False), name="frontend")
