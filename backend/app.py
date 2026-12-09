"""Single-project development API. Serve on loopback until project authentication lands."""
import json
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .db import engine
from .health import router as health_router

app = FastAPI(title="BugNuke", version="0.1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
site = Path(__file__).resolve().parents[1] / "frontend" / "out"
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]
Required = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


@app.middleware("http")
async def local_writes(request: Request, call_next):
    if request.method in {"PUT", "POST", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "Use the local BugNuke workspace to save changes."}, status_code=403)
    return await call_next(request)


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Case(Payload):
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
        if self.approved and (self.question or not all((self.actor, self.given, self.when, self.then, self.rule, self.source))):
            raise ValueError("Resolve open questions and complete the sourced business rule before approval.")
        return self


class Observation(Payload):
    case_id: UUID
    revision: int = Field(ge=1)
    environment: Literal["Staging", "Sandbox"]
    build: Required
    observed: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
    passed: bool


def case_view(row):
    return {**row.definition, "id": str(row.case_id), "revision": row.revision}


def run_view(row):
    case = case_view(row)
    return {
        "id": "MAN-" + str(row.id), "name": case["title"], "engine": case["engine"],
        "environment": row.environment, "build": row.build, "time": row.recorded_at.isoformat(),
        "businessCase": case,
        "checks": [{"name": case["when"], "expected": case["then"], "actual": row.observed, "passed": row.passed}],
    }


results_query = """SELECT m.*, c.definition FROM manual_result m
                   JOIN case_revision c USING (case_id, revision)"""


@app.get("/api/v1/workspace")
def workspace():
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn, conn.begin():
        cases = conn.execute(text("""SELECT * FROM (SELECT DISTINCT ON (case_id) * FROM case_revision
                    ORDER BY case_id, revision DESC) heads ORDER BY saved_at DESC, case_id"""))
        runs = conn.execute(text(results_query + " ORDER BY recorded_at DESC, id"))
        return {"cases": [case_view(c) for c in cases], "runs": [run_view(r) for r in runs]}


def lock(conn, key):
    conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})


@app.put("/api/v1/cases/{case_id}")
def save_case(case_id: UUID, case: Case):
    definition = case.model_dump(exclude={"revision"})
    with engine.begin() as conn:
        lock(conn, "case:" + str(case_id))
        head = conn.execute(text("SELECT * FROM case_revision WHERE case_id=:id ORDER BY revision DESC LIMIT 1"), {"id": case_id}).first()
        version = head.revision if head else 0
        if head and head.definition == definition and case.revision in (version, version - 1):
            return case_view(head)
        if case.revision != version:
            raise HTTPException(409, "This case changed. Copy your edits, then reload the workspace to review the latest revision.")
        row = conn.execute(text("""INSERT INTO case_revision (case_id, revision, definition)
               VALUES (:id, :rev, CAST(:definition AS jsonb)) RETURNING *"""),
               {"id": case_id, "rev": version + 1, "definition": json.dumps(definition)}).one()
        return case_view(row)


@app.put("/api/v1/manual-runs/{run_id}")
def record_run(run_id: UUID, result: Observation):
    values = result.model_dump()
    with engine.begin() as conn:
        lock(conn, "run:" + str(run_id))
        previous = conn.execute(text(results_query + " WHERE m.id=:id"), {"id": run_id}).first()
        if previous:
            if any(previous._mapping[k] != v for k, v in values.items()):
                raise HTTPException(409, "This run ID already has a different result.")
            return run_view(previous)
        source = conn.execute(text("SELECT definition FROM case_revision WHERE case_id=:case_id AND revision=:revision"), values).scalar_one_or_none()
        if not source or not source["approved"]:
            raise HTTPException(409, "Select an approved case revision before recording a run.")
        conn.execute(text("""INSERT INTO manual_result
            (id, case_id, revision, environment, build, observed, passed)
            VALUES (:id, :case_id, :revision, :environment, :build, :observed, :passed)"""),
            {**values, "id": run_id})
        return run_view(conn.execute(text(results_query + " WHERE m.id=:id"), {"id": run_id}).one())


@app.get("/", response_class=HTMLResponse)
def index():
    if not (site / "index.html").exists():
        raise HTTPException(503, "Build the frontend with npm run build in frontend/.")
    html = (site / "index.html").read_text()
    return HTMLResponse(html.replace("<head>", '<head><meta name="bugnuke-api" content="/api/v1">', 1),
                        headers={"Cache-Control": "no-store"})


app.include_router(health_router)


app.mount("/", StaticFiles(directory=site, check_dir=False), name="frontend")
