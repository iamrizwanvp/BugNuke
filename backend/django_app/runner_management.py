"""Project member operations for enrolled runners and pairing credentials."""

import secrets
from datetime import timedelta
from uuid import uuid4

from django.contrib.postgres.functions import TransactionNow
from django.db import connection
from django.db.models.functions import Coalesce

from backend.errors import HTTPException
from backend.identity import digest
from backend import runners

from .database import allow_auth_attempt, runtime_transaction
from .identity_views import project_transaction
from .models import AuditEvent, Runner, RunnerPairing


def pairing_token(project_id, principal):
    token = secrets.token_urlsafe(32)
    expires = runners.now() + timedelta(minutes=5)
    with project_transaction(principal, "maintainer"):
        RunnerPairing.objects.create(
            project_id=project_id,
            token_hash=digest(token),
            expires_at=expires,
            created_by_id=principal["user_id"],
        )
        AuditEvent.objects.create(
            project_id=project_id, user_id=principal["user_id"], action="runner.pairing_issued"
        )
    return {"token": token, "expires_at": expires}


def revoke_pairing(project_id, principal):
    with project_transaction(principal, "maintainer"):
        RunnerPairing.objects.filter(
            project_id=project_id, used_at__isnull=True, revoked_at__isnull=True
        ).update(revoked_at=TransactionNow())
        AuditEvent.objects.create(
            project_id=project_id, user_id=principal["user_id"], action="runner.pairing_revoked"
        )
    return {"status": "revoked"}


def list_runners(project_id, principal):
    with project_transaction(principal):
        return list(
            Runner.objects.filter(project_id=project_id)
            .order_by("-paired_at", "id")
            .values(
                "id", "name", "instance_id", "paired_at", "last_seen",
                "credential_expires_at", "revoked_at", "protocol", "platform", "capabilities",
            )
        )


def revoke(project_id, runner_id, principal):
    with project_transaction(principal, "maintainer"):
        updated = Runner.objects.filter(project_id=project_id, id=runner_id).update(
            revoked_at=Coalesce("revoked_at", TransactionNow())
        )
        if not updated:
            raise HTTPException(404, "Runner unavailable.")
        AuditEvent.objects.create(
            project_id=project_id, user_id=principal["user_id"], action="runner.revoked"
        )
    return {"status": "revoked"}


def pair(project_id, data, request):
    if not allow_auth_attempt(request, "runner-pair:" + str(project_id)):
        raise HTTPException(429, "Too many pairing attempts. Try again in 15 minutes.")
    runner_id, credential = uuid4(), secrets.token_urlsafe(32)
    with runtime_transaction():
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('bugnuke.project', %s, true)", [str(project_id)])
        code = (
            RunnerPairing.objects.select_for_update()
            .filter(project_id=project_id, token_hash=digest(data.token.get_secret_value()))
            .first()
        )
        if not code or code.used_at or code.revoked_at or code.expires_at <= runners.now():
            raise HTTPException(401, "Pairing token unavailable. Request a new token.")
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                ["runner:" + str(project_id) + str(data.instance_id)],
            )
        if Runner.objects.filter(project_id=project_id, instance_id=data.instance_id).exists():
            raise HTTPException(409, "This installation already has a runner identity.")
        expires = runners.now() + timedelta(days=90)
        Runner.objects.create(
            project_id=project_id,
            id=runner_id,
            name=data.name.strip(),
            instance_id=data.instance_id,
            credential_hash=digest(credential),
            credential_expires_at=expires,
            protocol=data.protocol,
            platform=data.platform,
        )
        code.used_at = TransactionNow()
        code.save(update_fields=["used_at"])
        AuditEvent.objects.create(
            project_id=project_id, user_id=code.created_by_id, action="runner.paired"
        )
    return {
        "runner_id": runner_id,
        "credential": credential,
        "credential_expires_at": expires,
        "protocol": 1,
    }


def hello(project_id, runner_id, data, request):
    credential = runners.bearer_credential(request)
    with runtime_transaction():
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('bugnuke.project', %s, true)", [str(project_id)])
        runner = (
            Runner.objects.select_for_update()
            .filter(project_id=project_id, id=runner_id)
            .first()
        )
        runners.require_runner_credential(runner, credential)
        runner.last_seen = TransactionNow()
        runner.capabilities = data.capabilities
        runner.save(update_fields=["last_seen", "capabilities"])
    return {
        "protocol": 1,
        "runner_id": runner_id,
        "status": "enrolled",
        "execution_enabled": False,
    }
