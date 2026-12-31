"""Write immutable project memory revisions within Django transactions."""

from uuid import UUID

from django.db import connection

from backend import memory
from backend.errors import HTTPException

from .catalog_queries import resolve_revision
from .identity_views import project_transaction
from .models import AuditEvent, CaseRevision, CatalogRevision, ManualResult, MemoryRevision


def head(project_id, item_id):
    return (
        MemoryRevision.objects.filter(project_id=project_id, id=item_id)
        .order_by("-revision")
        .first()
    )


def lock(project_id, item_id):
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", ["memory-project:" + str(project_id)])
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
        latest = CatalogRevision.objects.filter(project_id=project_id,id=source.id).order_by("-revision").first()
        if latest.revision != source.revision:
            raise HTTPException(409, "The source requirement changed. Link its current reviewed revision.")
    elif source.kind == "case":
        if not CaseRevision.objects.filter(
            project_id=project_id, case_id=source.id, revision=source.revision
        ).exists():
            raise HTTPException(422, "Case source revision unavailable.")
        latest = CaseRevision.objects.filter(project_id=project_id,case_id=source.id).order_by("-revision").first()
        if latest.revision != source.revision:
            raise HTTPException(409, "The source case changed. Link its current revision.")
    elif source.kind == "exploration":
        if not MemoryRevision.objects.filter(project_id=project_id,
                definition__source__kind="exploration", definition__source__id=str(source.id),
                definition__source__revision=source.revision, definition__has_key="evidence").exists():
            raise HTTPException(422, "Exploration evidence unavailable.")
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
        if data.source.kind == "exploration":
            evidence = MemoryRevision.objects.filter(project_id=project_id,
                definition__source__kind="exploration", definition__source__id=str(data.source.id),
                definition__source__revision=data.source.revision, definition__has_key="evidence").first()
            definition["evidence"] = evidence.definition["evidence"]
            definition["verification"] = {"state": "unverified"}
        if data.supersedes:
            previous = head(project_id, data.supersedes.id)
            if (
                not previous
                or previous.revision != data.supersedes.revision
                or previous.definition["state"] not in ("confirmed", "outdated")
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
        if data.state == "confirmed":
            validate_source(project_id, memory.Source(**current.definition["source"]))
        prior = current.definition.get("supersedes")
        if prior and data.state == "confirmed":
            prior_id = UUID(prior["id"])
            lock(project_id, prior_id)
            previous = head(project_id, prior_id)
            if (
                not previous
                or previous.revision != prior["revision"]
                or previous.definition["state"] not in ("confirmed", "outdated")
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


def invalidate(project_id, item_id, data, principal):
    with project_transaction(principal, "maintainer", "reviewer"):
        lock(project_id, item_id)
        current = head(project_id, item_id)
        if not current or current.revision != data.revision or current.definition["state"] != "confirmed":
            raise HTTPException(409, "Reload the confirmed memory revision.")
        saved = insert(project_id, item_id, current.revision + 1,
            {**current.definition, "state": "outdated", "reason": data.reason})
        AuditEvent.objects.create(project_id=project_id, user_id=principal["user_id"], action="memory.outdated")
        return memory.view(saved)


def pinned(project_id, definition, environment=None):
    from backend.project_knowledge import pin_knowledge
    lock(project_id, "dependencies")
    return pin_knowledge(definition.get("memory_refs", []),
        lambda id: memory.view(row) if (row := head(project_id, id)) else None,
        tenant=definition.get("tenant", ""), environment=environment,
        role=definition.get("actor", ""), module=definition.get("business_module", ""))


def affected(project_id, principal):
    with project_transaction(principal) as project:
        cases = CaseRevision.objects.filter(project_id=project).order_by("case_id", "-revision").distinct("case_id")
        result = []
        for case in cases:
            try:
                pinned(project, case.definition)
            except HTTPException as exc:
                result.append({"id": str(case.case_id), "revision": case.revision,
                    "title": case.definition["title"], "reason": exc.detail,
                    "memory_refs": case.definition.get("memory_refs", [])})
        return result


def source_changed(project_id, kind, identifier, revision, user_id):
    """Append invalidations without altering historical statements or cases."""
    lock(project_id, "dependencies")
    heads = MemoryRevision.objects.filter(project_id=project_id).order_by("id", "-revision").distinct("id")
    for row in list(heads):
        source = row.definition.get("source", {})
        if (row.definition.get("state") == "confirmed" and source.get("kind") == kind
                and source.get("id") == str(identifier) and source.get("revision") != revision):
            insert(project_id, row.id, row.revision + 1, {**row.definition,
                "state": "outdated", "reason": "Source " + kind + " changed to revision " + str(revision) + "."})
            AuditEvent.objects.create(project_id=project_id,user_id=user_id,action="memory.source_changed")


def environment_changed(project_id, name, revision, user_id):
    lock(project_id, "dependencies")
    rows = MemoryRevision.objects.filter(project_id=project_id).order_by("id", "-revision").distinct("id")
    for row in list(rows):
        definition = row.definition
        if (definition.get("state") == "confirmed" and definition.get("environment") == name
                and definition.get("evidence", {}).get("environment_revision", revision) != revision):
            insert(project_id, row.id, row.revision + 1, {**definition,
                "state": "outdated", "reason": "Environment configuration changed. Rediscover and review the workflow."})
            AuditEvent.objects.create(project_id=project_id,user_id=user_id,action="memory.environment_changed")
