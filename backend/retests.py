"""Freeze a retest preview and consume it once while recording an observation."""

import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
from .errors import HTTPException
from pydantic import Field
from sqlalchemy import text

from .identity import Input, project_transaction, digest
from .catalog import case_references
from .results import results_query, run_view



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


def preview(
    project_id: UUID, run_id: UUID, data: Retest, principal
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


class Start(Input):
    preview_token: str = Field(min_length=20, max_length=100)
    run_id: UUID
