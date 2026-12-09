"""Reviewed defect decisions retain the failing and verification results."""

import json
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import text

from .identity import Input, project_access, project_transaction, audit
from .results import results_query, run_view

router = APIRouter(prefix="/api/v1/projects/{project_id}/defects")


class Draft(Input):
    source_run_id: UUID
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=6000)


class Review(Input):
    revision: int = Field(ge=1)
    state: Literal["open", "rejected", "verified", "closed"]
    verification_run_id: UUID | None = None


def head(conn, id):
    return conn.execute(
        text(
            "SELECT * FROM defect_revision WHERE id=:id ORDER BY revision DESC LIMIT 1"
        ),
        {"id": id},
    ).first()


def view(row):
    return {**row.definition, "id": str(row.id), "revision": row.revision}


def insert(conn, project, id, revision, definition):
    return conn.execute(
        text("""INSERT INTO defect_revision(project_id,id,revision,definition)
        VALUES(:project,:id,:rev,CAST(:definition AS jsonb)) RETURNING *"""),
        {
            "project": project,
            "id": id,
            "rev": revision,
            "definition": json.dumps(definition),
        },
    ).one()


def lock(conn, project, id):
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": "defect:" + str(project) + str(id)},
    )


@router.get("")
def defects(project_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        rows = conn.execute(
            text("""SELECT * FROM(SELECT DISTINCT ON(id) * FROM defect_revision
             ORDER BY id,revision DESC) heads ORDER BY saved_at DESC,id""")
        ).all()
    return [view(row) for row in rows]


@router.get("/{item_id}/revisions")
def history(project_id: UUID, item_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        rows = conn.execute(
            text("SELECT * FROM defect_revision WHERE id=:id ORDER BY revision DESC"),
            {"id": item_id},
        ).all()
        if not rows:
            raise HTTPException(404, "Defect unavailable.")
        return [view(row) for row in rows]


@router.put("/{item_id}")
def draft(
    project_id: UUID, item_id: UUID, data: Draft, principal=Depends(project_access)
):
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        lock(conn, project_id, item_id)
        prior = head(conn, item_id)
        payload = {**data.model_dump(mode="json"), "state": "draft"}
        if prior:
            if prior.definition == payload:
                return view(prior)
            raise HTTPException(409, "This defect already has a different revision.")
        run = conn.execute(
            text(results_query + " WHERE m.id=:id"), {"id": data.source_run_id}
        ).first()
        if not run:
            raise HTTPException(404, "Source run unavailable.")
        if run.passed:
            raise HTTPException(422, "Choose a failed result to draft a defect.")
        saved = insert(conn, project_id, item_id, 1, payload)
        audit(conn, principal, "defect.drafted")
        return view(saved)


@router.post("/{item_id}/review")
def review(
    project_id: UUID, item_id: UUID, data: Review, principal=Depends(project_access)
):
    with project_transaction(principal, "maintainer", "reviewer") as conn:
        lock(conn, project_id, item_id)
        current = head(conn, item_id)
        if not current:
            raise HTTPException(404, "Defect unavailable.")
        if current.revision != data.revision:
            raise HTTPException(409, "Defect changed. Review its current revision.")
        allowed = {
            "draft": {"open", "rejected"},
            "open": {"verified"},
            "verified": {"closed", "open"},
            "closed": {"open"},
            "rejected": {"open"},
        }
        if data.state not in allowed[current.definition["state"]]:
            raise HTTPException(
                409, "This defect transition requires a different review step."
            )
        definition = {**current.definition, "state": data.state}
        if data.state == "verified":
            if not data.verification_run_id:
                raise HTTPException(422, "Select a passing fix-verification run.")
            run = conn.execute(
                text(results_query + " WHERE m.id=:id"),
                {"id": data.verification_run_id},
            ).first()
            if (
                not run
                or not run.passed
                or run.context.get("mode") != "verify_fix"
                or run.context.get("defect_id") != str(item_id)
                or run.context.get("source_run_id")
                != current.definition["source_run_id"]
            ):
                raise HTTPException(
                    422, "The selected run does not verify this defect."
                )
            definition["verification_run_id"] = str(data.verification_run_id)
        elif data.state == "open":
            definition.pop("verification_run_id", None)
        saved = insert(conn, project_id, item_id, current.revision + 1, definition)
        audit(conn, principal, "defect." + data.state)
        return view(saved)
