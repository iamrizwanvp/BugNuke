"""Save reviewed defect revisions in project-scoped Django transactions."""

from uuid import UUID

from django.db import connection

from backend import defects
from backend.errors import HTTPException

from .identity_views import project_transaction
from .models import AuditEvent, DefectRevision, ManualResult


def head(project_id, item_id):
    return (
        DefectRevision.objects.filter(project_id=project_id, id=item_id)
        .order_by("-revision")
        .first()
    )


def lock(project_id, item_id):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            ["defect:" + str(project_id) + str(item_id)],
        )


def insert(project_id, item_id, revision, definition):
    return DefectRevision.objects.create(
        project_id=project_id, id=item_id, revision=revision, definition=definition
    )


def draft(
    project_id: UUID, item_id: UUID, data: defects.Draft, principal
):
    with project_transaction(principal, "maintainer", "reviewer", "author"):
        lock(project_id, item_id)
        prior = head(project_id, item_id)
        payload = {**data.model_dump(mode="json"), "state": "draft"}
        if prior:
            if prior.definition == payload:
                return defects.view(prior)
            raise HTTPException(409, "This defect already has a different revision.")
        run = ManualResult.objects.filter(
            project_id=project_id, id=data.source_run_id
        ).first()
        if not run:
            raise HTTPException(404, "Source run unavailable.")
        if run.passed:
            raise HTTPException(422, "Choose a failed result to draft a defect.")
        saved = insert(project_id, item_id, 1, payload)
        AuditEvent.objects.create(
            project_id=project_id, user_id=principal["user_id"], action="defect.drafted"
        )
        return defects.view(saved)


def review(
    project_id: UUID, item_id: UUID, data: defects.Review, principal
):
    with project_transaction(principal, "maintainer", "reviewer"):
        lock(project_id, item_id)
        current = head(project_id, item_id)
        if not current:
            raise HTTPException(404, "Defect unavailable.")
        if current.revision != data.revision:
            raise HTTPException(409, "Defect changed. Review its current revision.")
        allowed = {
            "draft": {"open", "rejected"},
            "open": {"verified"},
            "verified": {"closed", "open"},
            "closed": {"open"},
            "rejected": {"open"},
        }
        if data.state not in allowed[current.definition["state"]]:
            raise HTTPException(
                409, "This defect transition requires a different review step."
            )
        definition = {**current.definition, "state": data.state}
        if data.state == "verified":
            if not data.verification_run_id:
                raise HTTPException(422, "Select a passing fix-verification run.")
            run = ManualResult.objects.filter(
                project_id=project_id, id=data.verification_run_id
            ).first()
            if (
                not run
                or not run.passed
                or run.context.get("mode") != "verify_fix"
                or run.context.get("defect_id") != str(item_id)
                or run.context.get("source_run_id")
                != current.definition["source_run_id"]
            ):
                raise HTTPException(
                    422, "The selected run does not verify this defect."
                )
            definition["verification_run_id"] = str(data.verification_run_id)
        elif data.state == "open":
            definition.pop("verification_run_id", None)
        saved = insert(project_id, item_id, current.revision + 1, definition)
        AuditEvent.objects.create(
            project_id=project_id, user_id=principal["user_id"], action="defect." + data.state
        )
        return defects.view(saved)
