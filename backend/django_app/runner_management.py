"""Project member operations for enrolled runners and pairing credentials."""

import secrets
from datetime import timedelta

from django.contrib.postgres.functions import TransactionNow
from django.db.models.functions import Coalesce

from backend.errors import HTTPException
from backend.identity import digest
from backend.runners import now

from .identity_views import project_transaction
from .models import AuditEvent, Runner, RunnerPairing


def pairing_token(project_id, principal):
    token = secrets.token_urlsafe(32)
    expires = now() + timedelta(minutes=5)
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
