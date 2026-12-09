"""Durable request admission. Claiming and execution remain disabled."""

import json
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import text
from .identity import Input, project_access, project_transaction, audit
from .retests import environment_revision
from .catalog import case_references

router = APIRouter(prefix="/api/v1/projects/{project_id}/execution/jobs")


class Submit(Input):
    case_id: UUID
    revision: int = Field(ge=1)
    runner_id: UUID
    environment: Literal["Staging", "Sandbox"]
    build: str = Field(min_length=1, max_length=160, pattern=r"\S")
    adapter: Literal["fixture_noop"]


def view(row):
    return {
        "id": row.id,
        "manifest": row.manifest,
        "state": row.state,
        "created_at": row.created_at,
        "execution_enabled": False,
    }


def lock(conn, project, id):
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": "execution:" + str(project) + str(id)},
    )


@router.put("/{job_id}", status_code=202)
def submit(
    project_id: UUID, job_id: UUID, data: Submit, principal=Depends(project_access)
):
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        lock(conn, project_id, job_id)
        request = data.model_dump(mode="json")
        prior = conn.execute(
            text("SELECT * FROM execution_job WHERE id=:id"), {"id": job_id}
        ).first()
        if prior:
            if prior.manifest["request"] != request:
                raise HTTPException(
                    409, "This job identity already has a different request."
                )
            return view(prior)
        case = conn.execute(
            text(
                "SELECT definition FROM case_revision WHERE case_id=:id AND revision=:revision"
            ),
            {"id": data.case_id, "revision": data.revision},
        ).scalar_one_or_none()
        if not case or not case["approved"]:
            raise HTTPException(409, "Select an approved case revision.")
        case_references(conn, case)
        runner = conn.execute(
            text(
                "SELECT 1 FROM runner WHERE id=:id AND revoked_at IS NULL AND credential_expires_at>now() AND capabilities ? 'fixture_noop' FOR SHARE"
            ),
            {"id": data.runner_id},
        ).first()
        if not runner:
            raise HTTPException(
                409, "Select an enrolled runner advertising the fixture capability."
            )
        manifest = {
            "request": request,
            "case": case,
            "environment_revision": environment_revision(conn, data.environment),
            "submitted_by": str(principal["user_id"]),
        }
        saved = conn.execute(
            text(
                "INSERT INTO execution_job(project_id,id,manifest) VALUES(:project,:id,CAST(:manifest AS jsonb)) RETURNING *"
            ),
            {"project": project_id, "id": job_id, "manifest": json.dumps(manifest)},
        ).one()
        audit(conn, principal, "execution.queued")
        return view(saved)


@router.get("")
def jobs(project_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        rows = conn.execute(
            text("SELECT * FROM execution_job ORDER BY created_at DESC,id LIMIT 100")
        ).all()
        return [view(row) for row in rows]


@router.post("/{job_id}/cancel")
def cancel(project_id: UUID, job_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        lock(conn, project_id, job_id)
        row = conn.execute(
            text(
                "UPDATE execution_job SET state=CASE WHEN state IN ('queued','running') THEN 'cancelled' ELSE state END WHERE id=:id RETURNING *"
            ),
            {"id": job_id},
        ).first()
        if not row:
            raise HTTPException(404, "Job unavailable.")
        audit(conn, principal, "execution.cancelled")
        return view(row)
