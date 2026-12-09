"""Write immutable project memory revisions within Django transactions."""

from uuid import UUID

from django.db import connection

from backend import memory
from backend.errors import HTTPException

from .catalog_queries import resolve_revision
from .identity_views import project_transaction
from .models import AuditEvent, CaseRevision, ManualResult, MemoryRevision


def head(project_id, item_id):
    return (
        MemoryRevision.objects.filter(project_id=project_id, id=item_id)
        .order_by("-revision")
        .first()
    )


def lock(project_id, item_id):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            ["memory:" + str(project_id) + str(item_id)],
        )


def insert(project_id, item_id, revision, definition):
    return MemoryRevision.objects.create(
        project_id=project_id, id=item_id, revision=revision, definition=definition
    )


def validate_source(project_id, source):
    if source.kind == "requirement":
        resolve_revision(project_id, source, "requirement", True)
    elif source.kind == "case":
        if not CaseRevision.objects.filter(
            project_id=project_id, case_id=source.id, revision=source.revision
        ).exists():
            raise HTTPException(422, "Case source revision unavailable.")
    elif not ManualResult.objects.filter(
        project_id=project_id, id=source.id, revision=source.revision
    ).exists():
        raise HTTPException(422, "Run source unavailable.")


def propose(
    project_id: UUID, item_id: UUID, data: memory.Proposal, principal
):
    with project_transaction(principal, "maintainer", "reviewer", "author"):
        lock(project_id, item_id)
        current = head(project_id, item_id)
        definition = data.model_dump(
            mode="json", exclude={"revision"}, exclude_none=True
        )
        definition["state"] = "proposed"
        if (
            current
            and current.definition == definition
            and data.revision in (current.revision, current.revision - 1)
        ):
            return memory.view(current)
        if (current.revision if current else 0) != data.revision:
            raise HTTPException(409, "Memory changed. Reload its latest revision.")
        if current and current.definition["state"] != "proposed":
            raise HTTPException(
                409, "Create a successor proposal for a reviewed entry."
            )
        validate_source(project_id, data.source)
        if data.supersedes:
            previous = head(project_id, data.supersedes.id)
            if (
                not previous
                or previous.revision != data.supersedes.revision
                or previous.definition["state"] != "confirmed"
            ):
                raise HTTPException(
                    409, "The predecessor is no longer the current confirmed entry."
                )
            if previous.definition["category"] != data.category:
                raise HTTPException(422, "Keep the predecessor's memory category.")
        saved = insert(project_id, item_id, data.revision + 1, definition)
        AuditEvent.objects.create(
            project_id=project_id, user_id=principal["user_id"], action="memory.proposed"
        )
        return memory.view(saved)


def review(
    project_id: UUID, item_id: UUID, data: memory.Decision, principal
):
    with project_transaction(principal, "maintainer", "reviewer"):
        lock(project_id, item_id)
        current = head(project_id, item_id)
        if not current:
            raise HTTPException(404, "Memory entry unavailable.")
        if (
            current.definition["state"] == data.state
            and current.revision == data.revision + 1
        ):
            return memory.view(current)
        if (
            current.revision != data.revision
            or current.definition["state"] != "proposed"
        ):
            raise HTTPException(409, "Review the current proposal revision.")
        validate_source(project_id, memory.Source(**current.definition["source"]))
        prior = current.definition.get("supersedes")
        if prior and data.state == "confirmed":
            prior_id = UUID(prior["id"])
            lock(project_id, prior_id)
            previous = head(project_id, prior_id)
            if (
                not previous
                or previous.revision != prior["revision"]
                or previous.definition["state"] != "confirmed"
            ):
                raise HTTPException(
                    409, "A competing proposal already changed this confirmed entry."
                )
            insert(
                project_id,
                prior_id,
                previous.revision + 1,
                {
                    **previous.definition,
                    "state": "superseded",
                    "successor": str(item_id),
                },
            )
        saved = insert(
            project_id,
            item_id,
            current.revision + 1,
            {**current.definition, "state": data.state},
        )
        AuditEvent.objects.create(
            project_id=project_id, user_id=principal["user_id"], action="memory." + data.state
        )
        return memory.view(saved)
