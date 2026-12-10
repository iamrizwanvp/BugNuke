"""Retest request payloads and the environment lookup used by runner admission."""

from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import text

from .identity import Input


class Retest(Input):
    mode: Literal["reproduce", "verify_fix"]
    environment: Literal["QA", "Staging", "Sandbox"]
    build: str = Field(min_length=1, max_length=160)
    defect_id: UUID | None = None


def environment_revision(conn, name):
    return conn.execute(
        text(
            "SELECT revision FROM project_environment WHERE name=:name ORDER BY revision DESC LIMIT 1"
        ),
        {"name": name},
    ).scalar_one_or_none()


class Start(Input):
    preview_token: str = Field(min_length=20, max_length=100)
    run_id: UUID
