"""Django request handling over the retained identity service and schema."""

from contextlib import contextmanager
from functools import wraps
import hmac
from types import SimpleNamespace
from uuid import uuid4
from django.db import IntegrityError, connection
from django.db.models import F
from django.db.models.functions import Now
from django.db.models.lookups import IsNull
from .models import (
    AppSession,
    AppUser,
    AuditEvent,
    Organization,
    OrganizationMember,
    Project,
    ProjectEnvironment,
    ProjectMember,
)
from django.http import JsonResponse, HttpResponse
from pydantic import ValidationError
from backend.errors import HTTPException
from backend import identity as service
from backend.secrets import cipher
from .database import allow_auth_attempt, runtime_transaction


@contextmanager
def project_transaction(principal, *roles):
    project_id = principal["project_id"]
    with runtime_transaction():
        with connection.cursor() as cursor:
            # Django has no FOR SHARE option. Keep the shared membership lock
            # until the scoped operation has finished.
            cursor.execute(
                "SELECT role FROM project_member WHERE project_id=%s AND user_id=%s FOR SHARE",
                [project_id, principal["user_id"]],
            )
            membership = cursor.fetchone()
            if membership is None:
                raise HTTPException(404, "Project unavailable.")
            if roles:
                service.require_role({"role": membership[0]}, *roles)
            cursor.execute(
                "SELECT set_config('bugnuke.project', %s, true)", [str(project_id)]
            )
        yield project_id


def authenticate(request):
    token = request.COOKIES.get(service.COOKIE, "")
    if not token:
        raise HTTPException(401, "Sign in to BugNuke.")
    with runtime_transaction():
        session = (
            AppSession.objects.filter(
                token_hash=service.digest(token), expires_at__gt=Now()
            )
            .values(
                "token_hash", "user_id", "csrf", email=F("user__email"), name=F("user__name")
            )
            .first()
        )
    if session is None:
        raise HTTPException(401, "Sign in to BugNuke.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        supplied = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(supplied, session["csrf"]):
            raise HTTPException(403, "Refresh your session before saving.")
    return session


def project_access(project_id, user_id):
    with runtime_transaction():
        membership = (
            ProjectMember.objects.filter(project_id=project_id, user_id=user_id)
            .values(
                "role",
                "project_id",
                "user_id",
                name=F("project__name"),
                organization_id=F("project__organization_id"),
            )
            .first()
        )
    if membership is None:
        raise HTTPException(404, "Project unavailable.")
    return membership


def endpoint(methods, model=None, authenticated=True, project=False, raw=False, status=200):
    def decorate(function):
        @wraps(function)
        def view(request, **kwargs):
            request.get_host()
            if request.method not in methods:
                return JsonResponse(
                    {"detail": "Method not allowed."},
                    status=405,
                    headers={"Allow": ", ".join(methods)},
                )
            response = HttpResponse()
            response.headers["Cache-Control"] = "no-store"
            try:
                if request.method not in ("GET", "HEAD", "OPTIONS"):
                    origin = request.headers.get("origin")
                    if origin and origin != request.build_absolute_uri("/").rstrip("/"):
                        raise HTTPException(
                            403, "Use the local BugNuke workspace to save changes."
                        )
                adapted = SimpleNamespace(
                    cookies=request.COOKIES,
                    headers=request.headers,
                    method=request.method,
                    body=b"" if raw else request.body,
                    read=request.read,
                    query=request.GET,
                    url=SimpleNamespace(scheme=request.scheme),
                    client=SimpleNamespace(
                        host=request.META.get("REMOTE_ADDR", "unknown")
                    ),
                )
                user = authenticate(request) if authenticated else None
                principal = (
                    project_access(kwargs["project_id"], user["user_id"])
                    if project
                    else None
                )
                data = None
                if model:
                    try:
                        data = model.model_validate_json(request.body)
                    except ValidationError as error:
                        return JsonResponse(
                            {
                                "detail": [
                                    {
                                        "loc": list(e["loc"]),
                                        "msg": e["msg"],
                                        "type": e["type"],
                                    }
                                    for e in error.errors()
                                ]
                            },
                            status=422,
                        )
                result = function(adapted, response, user, principal, data, **kwargs)
                if isinstance(result, HttpResponse):
                    return result
                output = JsonResponse(result, safe=not isinstance(result, list), status=status)
                output.cookies = response.cookies
                output.headers["Cache-Control"] = "no-store"
                return output
            except HTTPException as error:
                return JsonResponse(
                    {"detail": error.detail},
                    status=error.status_code,
                    headers={"Cache-Control": "no-store"},
                )

        return view

    return decorate


@endpoint(["POST"], service.Registration, authenticated=False)
def register(request, response, user, principal, data):
    if not allow_auth_attempt(request, data.email):
        raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.")
    encoded = service.password_hash(data.password)
    try:
        with runtime_transaction():
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(1276001)")
            if AppUser.objects.exists():
                organization = Organization.objects.create(id=uuid4(), name=data.organization)
                organization_id = organization.id
                project = Project.objects.create(
                    id=uuid4(), organization_id=organization_id, name="ERP workspace"
                )
                project_id = project.id
            else:
                organization_id, project_id = service.LEGACY_ORG, service.LEGACY_PROJECT
                Organization.objects.filter(id=organization_id).update(name=data.organization)
            account = AppUser.objects.create(
                id=uuid4(), email=data.email, name=data.name, password_hash=encoded
            )
            OrganizationMember.objects.create(organization_id=organization_id, user_id=account.id)
            ProjectMember.objects.create(project_id=project_id, user_id=account.id, role="maintainer")
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('bugnuke.project', %s, true)", [str(project_id)])
            AuditEvent.objects.create(
                user_id=account.id, project_id=project_id, action="account.registered"
            )
            token, fields = service.new_session(account.id)
            AppSession.objects.create(**fields)
    except IntegrityError:
        raise HTTPException(409, "This email cannot be registered. Try signing in.") from None
    service.set_session_cookie(response, token, request.url.scheme == "https")
    return {"csrf": fields["csrf"]}


@endpoint(["POST"], service.Credentials, authenticated=False)
def login(request, response, user, principal, data):
    if not allow_auth_attempt(request, data.email):
        raise HTTPException(429, "Too many sign-in attempts. Try again in 15 minutes.")
    with runtime_transaction():
        account = (
            AppUser.objects.filter(email=data.email).values("id", "password_hash").first()
        )
        password_hash = account["password_hash"] if account else service.DUMMY_PASSWORD
        password_matches = service.verify_password(data.password, password_hash)
        if account is None or not password_matches:
            raise HTTPException(401, "Email or password is incorrect.")
        old = request.cookies.get(service.COOKIE)
        if old:
            AppSession.objects.filter(token_hash=service.digest(old)).delete()
        token, fields = service.new_session(account["id"])
        AppSession.objects.create(**fields)
    service.set_session_cookie(response, token, request.url.scheme == "https")
    return {"csrf": fields["csrf"]}


@endpoint(["GET"])
def session(request, response, user, principal, data):
    with runtime_transaction():
        projects = list(
            ProjectMember.objects.filter(user_id=user["user_id"])
            .order_by("project__organization__name", "project__name", "project_id")
            .values(
                "role",
                id=F("project_id"),
                name=F("project__name"),
                organization_id=F("project__organization_id"),
                organization=F("project__organization__name"),
            )
        )
    return {
        "user": {"name": user["name"], "email": user["email"]},
        "csrf": user["csrf"],
        "projects": projects,
    }


@endpoint(["POST"])
def rotate(request, response, user, principal, data):
    with runtime_transaction():
        deleted, _ = AppSession.objects.filter(token_hash=user["token_hash"]).delete()
        if not deleted:
            raise HTTPException(401, "Session already rotated. Sign in again.")
        token, fields = service.new_session(user["user_id"])
        AppSession.objects.create(**fields)
    service.set_session_cookie(response, token, request.url.scheme == "https")
    return {"csrf": fields["csrf"]}


@endpoint(["POST"])
def logout(request, response, user, principal, data):
    with runtime_transaction():
        AppSession.objects.filter(token_hash=user["token_hash"]).delete()
    response.delete_cookie(service.COOKIE, path="/")
    return {"status": "signed_out"}


@endpoint(["POST"], service.Named)
def create_project(request, response, user, principal, data, organization_id):
    user_id = user["user_id"]
    with runtime_transaction():
        if not OrganizationMember.objects.filter(
            organization_id=organization_id, user_id=user_id
        ).exists():
            raise HTTPException(404, "Organization unavailable.")
        project = Project.objects.create(
            id=uuid4(), organization_id=organization_id, name=data.name
        )
        ProjectMember.objects.create(
            project_id=project.id, user_id=user_id, role="maintainer"
        )
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('bugnuke.project', %s, true)", [str(project.id)]
            )
        AuditEvent.objects.create(
            project_id=project.id, user_id=user_id, action="project.created"
        )
    return {"id": project.id}


@endpoint(["PUT"], service.Membership, project=True)
def members(request, response, user, principal, data, project_id):
    service.require_role(principal, "maintainer")
    with project_transaction(principal, "maintainer") as scoped_project:
        member_id = (
            AppUser.objects.filter(email=data.email.strip().lower())
            .values_list("id", flat=True)
            .first()
        )
        if member_id is None:
            raise HTTPException(404, "Ask this person to register first.")
        if member_id == principal["user_id"]:
            raise HTTPException(409, "Another maintainer must change your project role.")
        ProjectMember.objects.bulk_create(
            [ProjectMember(project_id=scoped_project, user_id=member_id, role=data.role)],
            update_conflicts=True,
            update_fields=["role"],
            unique_fields=["project", "user_id"],
        )
        AuditEvent.objects.create(
            project_id=scoped_project, user_id=principal["user_id"], action="membership.changed"
        )
    return {"status": "updated"}


@endpoint(["GET"], project=True)
def audit(request, response, user, principal, data, project_id):
    roles = ("maintainer", "reviewer")
    service.require_role(principal, *roles)
    with project_transaction(principal, *roles) as scoped_project:
        return list(
            AuditEvent.objects.filter(project_id=scoped_project)
            .order_by("-id")
            .values("action", "created_at")[:100]
        )


def public_profile(profile, maintainer):
    if not profile:
        return {}
    return {"profile": {
        "project_type": profile["project_type"],
        "description": profile["description"],
        "login_url": profile["login_url"],
        "accounts": [
            {"id": a["id"], "role": a["role"], "credential_configured": bool(a["secret"]),
             **({"email": a["email"]} if maintainer else {})}
            for a in profile["accounts"]
        ],
    }}


def save_profile(parsed, current):
    previous = current["profile"] if current else {}
    if parsed.profile is None:
        return previous
    old = {a["id"]: a for a in previous.get("accounts", [])}
    profile = parsed.profile.model_dump(exclude={"accounts"})
    accounts = []
    for account in parsed.profile.accounts:
        prior = old.get(str(account.id))
        if account.password is not None:
            secret = cipher().encrypt(account.password.get_secret_value().encode()).decode()
        elif prior and prior["email"] == account.email:
            secret = prior["secret"]
        else:
            raise HTTPException(422, "Enter a password for each new or changed account login.")
        accounts.append({"id": str(account.id), "role": account.role,
                         "email": account.email, "secret": secret})
    return {**profile, "accounts": accounts}


@endpoint(["GET", "PUT"], project=True)
def environments(request, response, user, principal, data, project_id):
    if request.method == "GET":
        with project_transaction(principal) as scoped_project:
            rows = list(
                ProjectEnvironment.objects.filter(project_id=scoped_project)
                .order_by("name", "-revision")
                .distinct("name")
                .values(
                    "name",
                    "revision",
                    "base_url",
                    "profile",
                    credential_configured=IsNull(F("secret"), False),
                )
            )
            for row in rows:
                row.update(public_profile(row.pop("profile"), principal["role"] == "maintainer"))
            return rows
    try:
        parsed = service.Environment.model_validate_json(request.body)
    except ValidationError as error:
        raise HTTPException(
            422,
            [
                {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]}
                for e in error.errors()
            ],
        ) from None
    with project_transaction(principal, "maintainer") as scoped_project:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                [str(scoped_project) + parsed.name],
            )
        current = (
            ProjectEnvironment.objects.filter(project_id=scoped_project, name=parsed.name)
            .order_by("-revision")
            .values("revision", "secret", "profile")
            .first()
        )
        revision = current["revision"] if current else 0
        if parsed.revision != revision:
            raise HTTPException(409, "Environment changed. Reload its latest settings.")
        secret = current["secret"] if current else None
        if parsed.credential is not None:
            value = parsed.credential.get_secret_value()
            secret = cipher().encrypt(value.encode()) if value else None
        settings = ProjectEnvironment.objects.create(
            project_id=scoped_project,
            name=parsed.name,
            revision=revision + 1,
            base_url=parsed.base_url,
            profile=save_profile(parsed, current),
            secret=secret,
        )
        from .memory_writes import environment_changed
        environment_changed(scoped_project, parsed.name, settings.revision, principal["user_id"])
        AuditEvent.objects.create(
            project_id=scoped_project,
            user_id=principal["user_id"],
            action="environment.updated",
        )
    return {
        "name": settings.name,
        "revision": settings.revision,
        "base_url": settings.base_url,
        "credential_configured": settings.secret is not None,
        **public_profile(settings.profile, True),
    }
