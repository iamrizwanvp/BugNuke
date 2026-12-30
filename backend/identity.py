"""Cookie sessions and explicit project authorization for the local workspace."""

from contextlib import contextmanager
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from .errors import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from urllib.parse import urlsplit
from sqlalchemy import text

from .db import engine

COOKIE = "bugnuke_session"
LEGACY_ORG = UUID("00000000-0000-0000-0000-000000000001")
LEGACY_PROJECT = UUID("00000000-0000-0000-0000-000000000002")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    derived = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=5
    ).hex()
    return salt + ":" + derived


DUMMY_PASSWORD = password_hash("nonexistent-user-dummy-password")


def verify_password(password, encoded):
    return hmac.compare_digest(password_hash(password, encoded.split(":")[0]), encoded)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=15, max_length=128)

    @field_validator("email")
    @classmethod
    def email_address(cls, value):
        value = value.strip().lower()
        if value.count("@") != 1 or any(c.isspace() for c in value):
            raise ValueError("Enter a valid email address.")
        return value


class Registration(Credentials):
    name: str = Field(min_length=1, max_length=100)
    organization: str = Field(min_length=1, max_length=100)

    @field_validator("name", "organization")
    @classmethod
    def nonblank_name(cls,value):
        if not value.strip():
            raise ValueError("Enter a name.")
        return value.strip()


class Named(Input):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Enter a name.")
        return value.strip()


class Membership(Input):
    email: str = Field(min_length=3, max_length=254)
    role: Literal["maintainer", "reviewer", "author", "viewer"]


def audit(connection, principal, action):
    connection.execute(
        text(
            "INSERT INTO audit_event (user_id,project_id,action) VALUES (:user,:project,:action)"
        ),
        {
            "user": principal["user_id"],
            "project": principal["project_id"],
            "action": action,
        },
    )


def set_scope(connection, project_id):
    connection.execute(
        text("SELECT set_config('bugnuke.project',:id,true)"), {"id": str(project_id)}
    )


def require_role(principal, *roles):
    if principal["role"] not in roles:
        raise HTTPException(403, "Your project role does not permit this action.")


@contextmanager
def project_transaction(principal, *roles):
    with engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT role FROM project_member WHERE project_id=:project AND user_id=:user FOR SHARE"
            ),
            {"project": principal["project_id"], "user": principal["user_id"]},
        ).first()
        if not row:
            raise HTTPException(404, "Project unavailable.")
        current = {**principal, "role": row.role}
        if roles:
            require_role(current, *roles)
        set_scope(conn, principal["project_id"])
        yield conn


def new_session(user_id):
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    return token, {
        "token_hash": digest(token),
        "user_id": user_id,
        "csrf": csrf,
        "expires_at": datetime.now(timezone.utc) + timedelta(hours=8),
    }


def set_session_cookie(response, token, secure):
    response.set_cookie(
        COOKIE,
        token,
        httponly=True,
        samesite="strict",
        secure=secure,
        max_age=28800,
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"


class TestAccount(Input):
    id: UUID
    role: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=1, max_length=254)
    password: SecretStr | None = Field(default=None, min_length=1, max_length=8192)

    @field_validator("role")
    @classmethod
    def role_name(cls, value):
        if not value.strip():
            raise ValueError("Enter a test role.")
        return value.strip()

    @field_validator("email")
    @classmethod
    def login_email(cls, value):
        value = value.strip()
        if "@" not in value:
            if not value or not all(c.isalnum() or c in "._-" for c in value):
                raise ValueError("Enter a username or email.")
            return value
        if value.startswith("@") or value.endswith("@"):
            raise ValueError("Enter a test account email.")
        return Credentials.email_address(value)


class EnvironmentProfile(Input):
    project_type: str = Field(min_length=1, max_length=120, pattern=r"\S")
    description: str = Field(default="", max_length=3000)
    login_url: str = Field(default="", max_length=2048)
    accounts: list[TestAccount]

    @field_validator("login_url")
    @classmethod
    def login_target(cls, value):
        if value:
            Environment.target_url(value)
        return value

    @field_validator("accounts")
    @classmethod
    def unique_accounts(cls, accounts):
        if len({a.id for a in accounts}) != len(accounts) or len(
            {(a.role.casefold(), a.email) for a in accounts}
        ) != len(accounts):
            raise ValueError("Each test account must have a distinct role and login combination.")
        return accounts


class Environment(Input):
    profile: EnvironmentProfile | None = None
    name: Literal["QA", "Staging", "Sandbox"]
    base_url: str = Field(min_length=1, max_length=2048)
    revision: int = Field(default=0, ge=0)
    credential: SecretStr | None = None

    @field_validator("base_url")
    @classmethod
    def target_url(cls, value):
        parts = urlsplit(value)
        if (
            parts.scheme not in ("https", "http")
            or not parts.hostname
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
        ):
            raise ValueError(
                "Use an HTTP(S) base URL with credentials entered separately."
            )
        return value.rstrip("/")

    @field_validator("credential")
    @classmethod
    def credential_size(cls, value):
        if value and len(value.get_secret_value()) > 8192:
            raise ValueError("Credential is too long.")
        return value
