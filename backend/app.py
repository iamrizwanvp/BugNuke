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


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Step(Payload):
    actor: Short = ""
    action: Note
    expected: Note


class Outcome(Payload):
    observed: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)
    ]
    passed: bool


class Case(Payload):
    steps: list[Step] | None = Field(default=None, min_length=1, max_length=50)
    module_ref: Reference | None = None
    workflow_ref: Reference | None = None
    requirement_ref: Reference | None = None
    dataset_ref: Reference | None = None
    automation_ref: Reference | None = None
    title: Required
    engine: Literal["Web UI", "Mobile App", "API", "Performance"]
    actor: Short
    given: Note
    when: Note
    then: Note
    rule: Note
    source: Short
    question: Note
    approved: bool
    revision: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def approval_requires_rule(self):
        if (
            self.approved
            and self.steps
            and any(not step.action or not step.expected for step in self.steps)
        ):
            raise ValueError("Complete each step's action and expected outcome.")
        if self.approved and (
            self.question
            or not all(
                (self.actor, self.given, self.when, self.then, self.rule, self.source)
            )
        ):
            raise ValueError(
                "Resolve open questions and complete the sourced business rule before approval."
            )
        return self


class Observation(Payload):
    preview_token: str | None = Field(default=None, max_length=100)
    checks: list[Outcome] | None = Field(default=None, min_length=1, max_length=50)
    case_id: UUID
    revision: int = Field(ge=1)
    environment: Literal["Staging", "Sandbox"]
    build: Required
    observed: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)
    ]
    passed: bool


@app.get("/api/v1/projects/{project_id}/workspace")
def workspace(project_id: UUID, principal=Depends(project_access)):
    with engine.connect().execution_options(
        isolation_level="REPEATABLE READ"
    ) as conn, conn.begin():
        set_scope(conn, project_id)
        cases = conn.execute(
            text(
                """SELECT * FROM (SELECT DISTINCT ON (case_id) * FROM case_revision
                    ORDER BY case_id, revision DESC) heads ORDER BY saved_at DESC, case_id"""
            )
        )
        runs = conn.execute(text(results_query + " ORDER BY recorded_at DESC, id"))
        return {
            "cases": [case_view(c) for c in cases],
            "runs": [run_view(r) for r in runs],
        }


def lock(conn, key):
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key}
    )


@app.get("/api/v1/projects/{project_id}/cases/{case_id}/revisions")
def case_history(project_id: UUID, case_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        rows = conn.execute(
            text(
                "SELECT * FROM case_revision WHERE case_id=:id ORDER BY revision DESC"
            ),
            {"id": case_id},
        ).all()
        if not rows:
            raise HTTPException(404, "Case unavailable.")
        return [case_view(row) for row in rows]


@app.put("/api/v1/projects/{project_id}/cases/{case_id}")
def save_case(
    project_id: UUID, case_id: UUID, case: Case, principal=Depends(project_access)
):
    require_role(principal, "maintainer", "reviewer", "author")
    if case.approved:
        require_role(principal, "maintainer", "reviewer")
    definition = case.model_dump(mode="json", exclude={"revision"}, exclude_none=True)
    roles = (
        ("maintainer", "reviewer")
        if case.approved
        else ("maintainer", "reviewer", "author")
    )
    with project_transaction(principal, *roles) as conn:
        case_references(conn, definition)
        lock(conn, "case:" + str(project_id) + str(case_id))
        head = conn.execute(
            text(
                "SELECT * FROM case_revision WHERE case_id=:id ORDER BY revision DESC LIMIT 1"
            ),
            {"id": case_id},
        ).first()
        version = head.revision if head else 0
        if (
            head
            and head.definition == definition
            and case.revision in (version, version - 1)
        ):
            return case_view(head)
        if case.revision != version:
            raise HTTPException(
                409,
                "This case changed. Copy your edits, then reload the workspace to review the latest revision.",
            )
        row = conn.execute(
            text(
                """INSERT INTO case_revision (project_id, case_id, revision, definition)
               VALUES (:project, :id, :rev, CAST(:definition AS jsonb)) RETURNING *"""
            ),
            {
                "project": project_id,
                "id": case_id,
                "rev": version + 1,
                "definition": json.dumps(definition),
            },
        ).one()
        audit(conn, principal, "case.approved" if case.approved else "case.drafted")
        return case_view(row)


@app.put("/api/v1/projects/{project_id}/manual-runs/{run_id}")
def record_run(
    project_id: UUID,
    run_id: UUID,
    result: Observation,
    principal=Depends(project_access),
):
    require_role(principal, "maintainer", "reviewer", "author")
    values = result.model_dump(exclude={"preview_token", "checks"})
    outcomes = [c.model_dump() for c in result.checks] if result.checks else None
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        lock(conn, "run:" + str(project_id) + str(run_id))
        previous = conn.execute(
            text(results_query + " WHERE m.id=:id"), {"id": run_id}
        ).first()
        if previous:
            if previous.checks != outcomes or any(
                previous._mapping[k] != v for k, v in values.items()
            ):
                raise HTTPException(409, "This run ID already has a different result.")
            if previous.context.get("mode"):
                token = conn.execute(
                    text(
                        "SELECT committed_run,user_id FROM retest_preview WHERE token_hash=:token"
                    ),
                    {"token": digest(result.preview_token or "")},
                ).first()
                if (
                    not token
                    or token.committed_run != run_id
                    or token.user_id != principal["user_id"]
                ):
                    raise HTTPException(409, "Replay the original retest preview.")
            elif result.preview_token:
                raise HTTPException(
                    409, "This result was recorded without a retest preview."
                )
            return run_view(previous)
        source = conn.execute(
            text(
                "SELECT definition FROM case_revision WHERE case_id=:case_id AND revision=:revision"
            ),
            values,
        ).scalar_one_or_none()
        if not source or not source["approved"]:
            raise HTTPException(
                409, "Select an approved case revision before recording a run."
            )
        if outcomes is not None:
            if len(outcomes) != len(steps(source)) or result.passed != all(
                c["passed"] for c in outcomes
            ):
                raise HTTPException(
                    422,
                    "Record one outcome per pinned step and a matching overall result.",
                )
        elif source.get("steps"):
            raise HTTPException(422, "Record an outcome for each pinned step.")
        context = (
            consume(conn, result.preview_token, run_id, principal, result)
            if result.preview_token
            else {
                "environment_revision": environment_revision(conn, result.environment)
            }
        )
        conn.execute(
            text(
                """INSERT INTO manual_result
            (project_id, id, case_id, revision, environment, build, observed, passed,checks,context)
            VALUES (:project,:id,:case_id,:revision,:environment,:build,:observed,:passed,CAST(:checks AS jsonb),CAST(:context AS jsonb))"""
            ),
            {
                **values,
                "project": project_id,
                "id": run_id,
                "checks": json.dumps(outcomes),
                "context": json.dumps(context),
            },
        )
        audit(conn, principal, "run.recorded")
        recorded = run_view(
            conn.execute(text(results_query + " WHERE m.id=:id"), {"id": run_id}).one()
        )
        record_observation(conn, project_id, recorded)
        return recorded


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
