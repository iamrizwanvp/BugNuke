"""Enrollment only; runner credentials grant no user or environment access."""

import json
import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, SecretStr, field_validator
from sqlalchemy import text
from .db import engine
from .identity import (
    Input,
    project_access,
    project_transaction,
    set_scope,
    digest,
    audit,
    throttle,
)

router = APIRouter(prefix="/api/v1/projects/{project_id}/runners")


def now():
    return datetime.now(timezone.utc)


class Pair(Input):
    token: SecretStr = Field(min_length=20, max_length=100)
    instance_id: UUID
    name: str = Field(min_length=1, max_length=160)
    protocol: Literal[1]
    platform: Literal["linux"]

    @field_validator("name")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Enter a runner name.")
        return value.strip()


class Hello(Input):
    protocol: Literal[1]
    platform: Literal["linux"]
    capabilities: list[Literal["fixture_noop"]] = Field(
        default_factory=list, max_length=1
    )


@router.post("/pairing-tokens")
def pairing_token(project_id: UUID, principal=Depends(project_access)):
    token = secrets.token_urlsafe(32)
    expires = now() + timedelta(minutes=5)
    with project_transaction(principal, "maintainer") as conn:
        conn.execute(
            text(
                """INSERT INTO runner_pairing(project_id,token_hash,expires_at,created_by)
            VALUES(:project,:token,:expires,:user)"""
            ),
            {
                "project": project_id,
                "token": digest(token),
                "expires": expires,
                "user": principal["user_id"],
            },
        )
        audit(conn, principal, "runner.pairing_issued")
    return {"token": token, "expires_at": expires}


@router.post("/pairing-tokens/revoke")
def revoke_pairing(project_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal, "maintainer") as conn:
        conn.execute(
            text(
                "UPDATE runner_pairing SET revoked_at=now() WHERE used_at IS NULL AND revoked_at IS NULL"
            )
        )
        audit(conn, principal, "runner.pairing_revoked")
    return {"status": "revoked"}


@router.post("/pair")
def pair(project_id: UUID, data: Pair, request: Request):
    if not throttle(request, "runner-pair:" + str(project_id)):
        raise HTTPException(429, "Too many pairing attempts. Try again in 15 minutes.")
    rid, credential = uuid4(), secrets.token_urlsafe(32)
    with engine.begin() as conn:
        set_scope(conn, project_id)
        code = conn.execute(
            text("SELECT * FROM runner_pairing WHERE token_hash=:token FOR UPDATE"),
            {"token": digest(data.token.get_secret_value())},
        ).first()
        if not code or code.used_at or code.revoked_at or code.expires_at <= now():
            raise HTTPException(401, "Pairing token unavailable. Request a new token.")
        # Serialize an installation identity so concurrent tokens cannot enroll it twice.
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": "runner:" + str(project_id) + str(data.instance_id)},
        )
        prior = conn.execute(
            text("SELECT id FROM runner WHERE instance_id=:instance"),
            {"instance": data.instance_id},
        ).first()
        if prior:
            raise HTTPException(409, "This installation already has a runner identity.")
        expires = now() + timedelta(days=90)
        conn.execute(
            text(
                """INSERT INTO runner(project_id,id,name,instance_id,credential_hash,credential_expires_at,protocol,platform)
            VALUES(:project,:id,:name,:instance,:credential,:expires,:protocol,:platform)"""
            ),
            {
                "project": project_id,
                "id": rid,
                "name": data.name.strip(),
                "instance": data.instance_id,
                "credential": digest(credential),
                "expires": expires,
                "protocol": data.protocol,
                "platform": data.platform,
            },
        )
        conn.execute(
            text("UPDATE runner_pairing SET used_at=now() WHERE token_hash=:token"),
            {"token": digest(data.token.get_secret_value())},
        )
        audit(
            conn,
            {"project_id": project_id, "user_id": code.created_by},
            "runner.paired",
        )
    return {
        "runner_id": rid,
        "credential": credential,
        "credential_expires_at": expires,
        "protocol": 1,
    }


@contextmanager
def runner_transaction(project_id, runner_id, request):
    scheme, _, credential = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not credential or len(credential) > 100:
        raise HTTPException(401, "Runner credential required.")
    with engine.begin() as conn:
        set_scope(conn, project_id)
        runner = conn.execute(
            text("SELECT * FROM runner WHERE id=:id FOR UPDATE"), {"id": runner_id}
        ).first()
        if (
            not runner
            or runner.revoked_at
            or runner.credential_expires_at <= now()
            or not secrets.compare_digest(runner.credential_hash, digest(credential))
        ):
            raise HTTPException(
                401, "Runner credential unavailable. Contact a project maintainer."
            )
        yield conn, runner


@router.post("/{runner_id}/hello")
def hello(project_id: UUID, runner_id: UUID, data: Hello, request: Request):
    with runner_transaction(project_id, runner_id, request) as (conn, runner):
        conn.execute(
            text(
                "UPDATE runner SET last_seen=now(),capabilities=CAST(:capabilities AS jsonb) WHERE id=:id"
            ),
            {"id": runner_id, "capabilities": json.dumps(data.capabilities)},
        )
    return {
        "protocol": 1,
        "runner_id": runner_id,
        "status": "enrolled",
        "execution_enabled": False,
    }


@router.get("")
def list_runners(project_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        rows = (
            conn.execute(
                text(
                    """SELECT id,name,instance_id,paired_at,last_seen,credential_expires_at,
            revoked_at,protocol,platform,capabilities FROM runner ORDER BY paired_at DESC,id"""
                )
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]


@router.post("/{runner_id}/revoke")
def revoke(project_id: UUID, runner_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal, "maintainer") as conn:
        row = conn.execute(
            text(
                "UPDATE runner SET revoked_at=coalesce(revoked_at,now()) WHERE id=:id RETURNING id"
            ),
            {"id": runner_id},
        ).first()
        if not row:
            raise HTTPException(404, "Runner unavailable.")
        audit(conn, principal, "runner.revoked")
    return {"status": "revoked"}
