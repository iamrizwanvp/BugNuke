"""Enrollment only; runner credentials grant no user or environment access."""

import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID
from .errors import HTTPException
from pydantic import Field, SecretStr, field_validator
from sqlalchemy import text
from .db import engine
from .identity import (
    Input,
    set_scope,
    digest,
)



def now():
    return datetime.now(timezone.utc)


class Pair(Input):
    token: SecretStr = Field(min_length=20, max_length=100)
    instance_id: UUID
    name: str = Field(min_length=1, max_length=160)
    protocol: Literal[1]
    platform: Literal["linux", "windows"]

    @field_validator("name")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Enter a runner name.")
        return value.strip()


class Hello(Input):
    protocol: Literal[1]
    platform: Literal["linux", "windows"]
    capabilities: list[Literal["fixture_noop", "playwright"]] = Field(
        default_factory=list, max_length=1
    )


def bearer_credential(request):
    scheme, _, credential = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not credential or len(credential) > 100:
        raise HTTPException(401, "Runner credential required.")
    return credential


def require_runner_credential(runner, credential):
    if (
        not runner
        or runner.revoked_at
        or runner.credential_expires_at <= now()
        or not secrets.compare_digest(runner.credential_hash, digest(credential))
    ):
        raise HTTPException(
            401, "Runner credential unavailable. Contact a project maintainer."
        )


@contextmanager
def runner_transaction(project_id, runner_id, request):
    credential = bearer_credential(request)
    with engine.begin() as conn:
        set_scope(conn, project_id)
        runner = conn.execute(
            text("SELECT * FROM runner WHERE id=:id FOR UPDATE"), {"id": runner_id}
        ).first()
        require_runner_credential(runner, credential)
        yield conn, runner
