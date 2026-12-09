"""Cookie sessions and explicit project authorization for the local workspace."""

from contextlib import contextmanager
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from urllib.parse import urlsplit
from .secrets import cipher
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .db import engine

router = APIRouter(prefix="/api/v1")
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


def authenticate(request: Request):
    token = request.cookies.get(COOKIE, "")
    with engine.begin() as conn:
        row = (
            conn.execute(
                text(
                    """SELECT s.*,u.email,u.name FROM app_session s
            JOIN app_user u ON s.user_id=u.id WHERE token_hash=:token AND expires_at>now()"""
                ),
                {"token": digest(token)},
            )
            .mappings()
            .first()
        )
    if not row:
        raise HTTPException(401, "Sign in to BugNuke.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        supplied = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(supplied, row["csrf"]):
            raise HTTPException(403, "Refresh your session before saving.")
    return dict(row)


def project_access(project_id: UUID, session=Depends(authenticate)):
    with engine.begin() as conn:
        row = (
            conn.execute(
                text(
                    """SELECT m.role,p.name,p.organization_id FROM project_member m
             JOIN project p ON p.id=m.project_id WHERE m.project_id=:project AND m.user_id=:user"""
                ),
                {"project": project_id, "user": session["user_id"]},
            )
            .mappings()
            .first()
        )
    if not row:
        raise HTTPException(404, "Project unavailable.")
    return {**dict(row), "project_id": project_id, "user_id": session["user_id"]}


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


def issue_session(conn, user_id, response, secure):
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    conn.execute(
        text("""INSERT INTO app_session(token_hash,user_id,csrf,expires_at)
                VALUES (:token,:user,:csrf,:expires)"""),
        {
            "token": digest(token),
            "user": user_id,
            "csrf": csrf,
            "expires": datetime.now(timezone.utc) + timedelta(hours=8),
        },
    )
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
    return csrf


def throttle(request, email):
    # A shared DB window survives restarts and is bounded per peer and account.
    keys = [
        "peer:" + (request.client.host if request.client else "unknown"),
        "email:" + email,
    ]
    with engine.begin() as conn:
        for key in keys:
            attempts = conn.execute(
                text("""INSERT INTO auth_attempt(key,attempts) VALUES (:key,1)
               ON CONFLICT(key) DO UPDATE SET
                 attempts=CASE WHEN auth_attempt.window_start<now()-interval '15 minutes' THEN 1 ELSE auth_attempt.attempts+1 END,
                 window_start=CASE WHEN auth_attempt.window_start<now()-interval '15 minutes' THEN now() ELSE auth_attempt.window_start END
               RETURNING attempts"""),
                {"key": digest(key)},
            ).scalar_one()
            if attempts > 40:
                # Return after commit so blocked requests keep their counter.
                return False
    return True


@router.post("/auth/register")
def register(data: Registration, request: Request, response: Response):
    if not throttle(request, data.email):
        raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.")
    uid, org, project = uuid4(), uuid4(), uuid4()
    encoded = password_hash(data.password)
    try:
        with engine.begin() as conn:
            conn.execute(text("SELECT pg_advisory_xact_lock(1276001)"))
            first = not conn.execute(
                text("SELECT EXISTS(SELECT 1 FROM app_user)")
            ).scalar_one()
            if first:
                org, project = LEGACY_ORG, LEGACY_PROJECT
                conn.execute(
                    text("UPDATE organization SET name=:name WHERE id=:id"),
                    {"name": data.organization, "id": org},
                )
            else:
                conn.execute(
                    text("INSERT INTO organization VALUES (:id,:name)"),
                    {"id": org, "name": data.organization},
                )
                conn.execute(
                    text("INSERT INTO project VALUES (:id,:org,'ERP workspace')"),
                    {"id": project, "org": org},
                )
            conn.execute(
                text("INSERT INTO app_user VALUES (:id,:email,:name,:password)"),
                {
                    "id": uid,
                    "email": data.email,
                    "name": data.name,
                    "password": encoded,
                },
            )
            conn.execute(
                text("INSERT INTO org_member VALUES (:org,:user)"),
                {"org": org, "user": uid},
            )
            conn.execute(
                text("INSERT INTO project_member VALUES (:project,:user,'maintainer')"),
                {"project": project, "user": uid},
            )
            set_scope(conn, project)
            audit(conn, {"user_id": uid, "project_id": project}, "account.registered")
            csrf = issue_session(conn, uid, response, request.url.scheme == "https")
    except IntegrityError:
        raise HTTPException(
            409, "This email cannot be registered. Try signing in."
        ) from None
    return {"csrf": csrf}


@router.post("/auth/login")
def login(data: Credentials, request: Request, response: Response):
    if not throttle(request, data.email):
        raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.")
    with engine.begin() as conn:
        user = (
            conn.execute(
                text("SELECT * FROM app_user WHERE email=:email"), {"email": data.email}
            )
            .mappings()
            .first()
        )
        if not verify_password(
            data.password, user["password_hash"] if user else DUMMY_PASSWORD
        ):
            raise HTTPException(401, "Email or password is incorrect.")
        old = request.cookies.get(COOKIE)
        if old:
            conn.execute(
                text("DELETE FROM app_session WHERE token_hash=:token"),
                {"token": digest(old)},
            )
        return {
            "csrf": issue_session(
                conn, user["id"], response, request.url.scheme == "https"
            )
        }


@router.get("/auth/session")
def session(response: Response, user=Depends(authenticate)):
    response.headers["Cache-Control"] = "no-store"
    with engine.begin() as conn:
        projects = (
            conn.execute(
                text(
                    """SELECT p.id,p.name,p.organization_id,o.name AS organization,m.role
            FROM project p JOIN organization o ON o.id=p.organization_id
            JOIN project_member m ON m.project_id=p.id WHERE m.user_id=:user ORDER BY o.name,p.name,p.id"""
                ),
                {"user": user["user_id"]},
            )
            .mappings()
            .all()
        )
    return {
        "user": {"name": user["name"], "email": user["email"]},
        "csrf": user["csrf"],
        "projects": [dict(p) for p in projects],
    }


@router.post("/auth/rotate")
def rotate(request: Request, response: Response, user=Depends(authenticate)):
    with engine.begin() as conn:
        old = conn.execute(
            text("DELETE FROM app_session WHERE token_hash=:token RETURNING user_id"),
            {"token": user["token_hash"]},
        ).scalar_one_or_none()
        if not old:
            raise HTTPException(401, "Session already rotated. Sign in again.")
        return {
            "csrf": issue_session(
                conn, user["user_id"], response, request.url.scheme == "https"
            )
        }


@router.post("/auth/logout")
def logout(response: Response, user=Depends(authenticate)):
    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM app_session WHERE token_hash=:token"),
            {"token": user["token_hash"]},
        )
    response.delete_cookie(COOKIE, path="/")
    return {"status": "signed_out"}


@router.post("/organizations/{organization_id}/projects")
def create_project(organization_id: UUID, data: Named, user=Depends(authenticate)):
    pid = uuid4()
    with engine.begin() as conn:
        # org_member tracks owners, project_member holds delegated project access.
        owner = conn.execute(
            text(
                "SELECT 1 FROM org_member WHERE organization_id=:org AND user_id=:user"
            ),
            {"org": organization_id, "user": user["user_id"]},
        ).first()
        if not owner:
            raise HTTPException(404, "Organization unavailable.")
        conn.execute(
            text("INSERT INTO project VALUES (:id,:org,:name)"),
            {"id": pid, "org": organization_id, "name": data.name},
        )
        conn.execute(
            text("INSERT INTO project_member VALUES (:project,:user,'maintainer')"),
            {"project": pid, "user": user["user_id"]},
        )
        set_scope(conn, pid)
        audit(conn, {"project_id": pid, "user_id": user["user_id"]}, "project.created")
    return {"id": pid}


@router.put("/projects/{project_id}/members")
def membership(project_id: UUID, data: Membership, principal=Depends(project_access)):
    require_role(principal, "maintainer")
    with project_transaction(principal, "maintainer") as conn:
        member = conn.execute(
            text("SELECT id FROM app_user WHERE email=:email"),
            {"email": data.email.strip().lower()},
        ).scalar_one_or_none()
        if not member:
            raise HTTPException(404, "Ask this person to register first.")
        if member == principal["user_id"]:
            raise HTTPException(
                409, "Another maintainer must change your project role."
            )
        conn.execute(
            text("""INSERT INTO project_member VALUES (:project,:user,:role)
             ON CONFLICT(project_id,user_id) DO UPDATE SET role=excluded.role"""),
            {"project": project_id, "user": member, "role": data.role},
        )
        set_scope(conn, project_id)
        audit(conn, principal, "membership.changed")
    return {"status": "updated"}


@router.get("/projects/{project_id}/audit")
def audit_history(project_id: UUID, principal=Depends(project_access)):
    require_role(principal, "maintainer", "reviewer")
    with project_transaction(principal, "maintainer", "reviewer") as conn:
        set_scope(conn, project_id)
        rows = (
            conn.execute(
                text(
                    "SELECT action,created_at FROM audit_event ORDER BY id DESC LIMIT 100"
                )
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]


class Environment(Input):
    name: Literal["Staging", "Sandbox"]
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


@router.get("/projects/{project_id}/environments")
def environments(project_id: UUID, principal=Depends(project_access)):
    with project_transaction(principal) as conn:
        rows = (
            conn.execute(
                text(
                    """SELECT DISTINCT ON (name) name,revision,base_url,secret IS NOT NULL AS credential_configured
            FROM project_environment ORDER BY name,revision DESC"""
                )
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]


@router.put("/projects/{project_id}/environments")
def environment(project_id: UUID, data: Environment, principal=Depends(project_access)):
    with project_transaction(principal, "maintainer") as conn:
        conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": str(project_id) + data.name},
        )
        current = (
            conn.execute(
                text(
                    "SELECT * FROM project_environment WHERE name=:name ORDER BY revision DESC LIMIT 1"
                ),
                {"name": data.name},
            )
            .mappings()
            .first()
        )
        revision = current["revision"] if current else 0
        if data.revision != revision:
            raise HTTPException(409, "Environment changed. Reload its latest settings.")
        secret = current["secret"] if current else None
        if data.credential is not None:
            value = data.credential.get_secret_value()
            secret = cipher().encrypt(value.encode()) if value else None
        conn.execute(
            text(
                """INSERT INTO project_environment(project_id,name,revision,base_url,secret)
            VALUES (:project,:name,:revision,:url,:secret)"""
            ),
            {
                "project": project_id,
                "name": data.name,
                "revision": revision + 1,
                "url": data.base_url,
                "secret": secret,
            },
        )
        audit(conn, principal, "environment.updated")
    return {
        "name": data.name,
        "revision": revision + 1,
        "base_url": data.base_url,
        "credential_configured": secret is not None,
    }
