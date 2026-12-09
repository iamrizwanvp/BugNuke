"""Freeze a retest preview and consume it once while recording an observation."""

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import text

from .identity import Input, project_access, project_transaction, digest
from .catalog import case_references
from .results import results_query, run_view

router = APIRouter(prefix="/api/v1/projects/{project_id}/runs")


class Retest(Input):
    mode: Literal["reproduce", "verify_fix"]
    environment: Literal["Staging", "Sandbox"]
    build: str = Field(min_length=1, max_length=160)
    defect_id: UUID | None = None


def environment_revision(conn, name):
    return conn.execute(
        text(
            "SELECT revision FROM project_environment WHERE name=:name ORDER BY revision DESC LIMIT 1"
        ),
        {"name": name},
    ).scalar_one_or_none()


@router.post("/{run_id}/retest-preview")
def preview(
    project_id: UUID, run_id: UUID, data: Retest, principal=Depends(project_access)
):
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        row = conn.execute(
            text(results_query + " WHERE m.id=:id"), {"id": run_id}
        ).first()
        if not row:
            raise HTTPException(404, "Source run unavailable.")
        source = run_view(row)
        chosen = row
        if data.mode == "verify_fix":
            chosen = conn.execute(
                text(
                    "SELECT * FROM case_revision WHERE case_id=:id ORDER BY revision DESC LIMIT 1"
                ),
                {"id": row.case_id},
            ).first()
        if not chosen.definition["approved"]:
            raise HTTPException(
                409, "Approve the selected case revision before retesting."
            )
        case_references(conn, chosen.definition)
        if data.defect_id:
            defect = conn.execute(
                text(
                    "SELECT definition FROM defect_revision WHERE id=:id ORDER BY revision DESC LIMIT 1"
                ),
                {"id": data.defect_id},
            ).scalar_one_or_none()
            if not defect or defect["source_run_id"] != str(run_id):
                raise HTTPException(422, "Choose a defect linked to this source run.")
        manifest = {
            "source_run_id": str(run_id),
            "mode": data.mode,
            "case_id": str(row.case_id),
            "revision": chosen.revision,
            "environment": data.environment,
            "build": data.build.strip(),
            "environment_revision": environment_revision(conn, data.environment),
            "defect_id": str(data.defect_id) if data.defect_id else None,
            "case_head": conn.execute(
                text("SELECT max(revision) FROM case_revision WHERE case_id=:id"),
                {"id": row.case_id},
            ).scalar_one(),
        }
        token = secrets.token_urlsafe(32)
        expires = datetime.now(timezone.utc) + timedelta(minutes=10)
        conn.execute(
            text(
                """INSERT INTO retest_preview(token_hash,project_id,user_id,manifest,expires_at)
            VALUES(:token,:project,:user,CAST(:manifest AS jsonb),:expires)"""
            ),
            {
                "token": digest(token),
                "project": project_id,
                "user": principal["user_id"],
                "manifest": json.dumps(manifest),
                "expires": expires,
            },
        )
    return {
        "token": token,
        "expires_at": expires,
        "manifest": manifest,
        "previous_case": source["businessCase"],
        "selected_case": {
            **chosen.definition,
            "id": str(row.case_id),
            "revision": chosen.revision,
        },
    }


def consume(conn, token, run_id, principal, result=None):
    row = (
        conn.execute(
            text("SELECT * FROM retest_preview WHERE token_hash=:token FOR UPDATE"),
            {"token": digest(token)},
        )
        .mappings()
        .first()
    )
    if not row or row["user_id"] != principal["user_id"]:
        raise HTTPException(409, "Preview unavailable. Create a new preview.")
    if row["committed_run"] and row["committed_run"] != run_id:
        raise HTTPException(409, "This preview already created a result.")
    manifest = row["manifest"]
    if result is not None and any(
        str(getattr(result, key)) != str(manifest[key])
        for key in ("case_id", "revision", "environment", "build")
    ):
        raise HTTPException(409, "The observation differs from its preview.")
    if row["committed_run"] == run_id:
        return manifest
    if row["expires_at"] <= datetime.now(timezone.utc):
        raise HTTPException(409, "Preview expired. Review a new preview.")
    if manifest["mode"] == "verify_fix":
        head = conn.execute(
            text("SELECT max(revision) FROM case_revision WHERE case_id=:id"),
            {"id": UUID(manifest["case_id"])},
        ).scalar_one()
        if head != manifest["case_head"]:
            raise HTTPException(409, "The case changed. Review a new preview.")
    if (
        environment_revision(conn, manifest["environment"])
        != manifest["environment_revision"]
    ):
        raise HTTPException(409, "Environment settings changed. Review a new preview.")
    conn.execute(
        text("UPDATE retest_preview SET committed_run=:run WHERE token_hash=:token"),
        {"run": run_id, "token": digest(token)},
    )
    return manifest


class Start(Input):
    preview_token: str = Field(min_length=20, max_length=100)
    run_id: UUID


@router.post("/{run_id}/retest-start")
def start(
    project_id: UUID, run_id: UUID, data: Start, principal=Depends(project_access)
):
    with project_transaction(principal, "maintainer", "reviewer", "author") as conn:
        if conn.execute(
            text("SELECT 1 FROM manual_result WHERE id=:id"), {"id": data.run_id}
        ).first():
            raise HTTPException(409, "This result is already recorded.")
        manifest = consume(conn, data.preview_token, data.run_id, principal)
        if manifest["source_run_id"] != str(run_id):
            raise HTTPException(409, "The preview belongs to another source run.")
    return {"run_id": data.run_id}
