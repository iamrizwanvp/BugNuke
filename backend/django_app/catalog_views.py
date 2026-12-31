"""Django transport for reviewed catalog and suite history."""

from functools import partial

from django.db import connection
from django.db.models import F, Q, Window
from django.db.models.functions import RowNumber

from backend.errors import HTTPException
from backend import catalog as service
from backend.results import case_view
from .catalog_queries import resolve_revision
from .order_views import lock_rules
from .identity_views import endpoint, project_transaction
from .models import AuditEvent, CaseRevision, CatalogRevision


@endpoint(["GET"], project=True)
def catalog(request, response, user, principal, data, project_id):
    with project_transaction(principal) as scoped_project:
        revisions = (
            CatalogRevision.objects.filter(project_id=scoped_project)
            .annotate(
                position=Window(
                    expression=RowNumber(),
                    partition_by=F("id"),
                    order_by=F("revision").desc(),
                )
            )
            .filter(position=1)
            .order_by("-saved_at", "id")
        )
        return [service.view(row) for row in revisions]


@endpoint(["PUT"], service.Definition, project=True)
def save(request, response, user, principal, data, project_id, item_id):
    roles = (
        ("maintainer", "reviewer")
        if data.approved
        else ("maintainer", "reviewer", "author")
    )
    with project_transaction(principal, *roles) as scoped_project:
        if data.kind in ("requirement", "module", "workflow"):
            lock_rules(scoped_project)
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                [str(scoped_project) + str(item_id)],
            )
        head = (
            CatalogRevision.objects.filter(project_id=scoped_project, id=item_id)
            .order_by("-revision")
            .first()
        )
        version = head.revision if head else 0
        payload = data.model_dump(
            mode="json", exclude={"revision", "code"}, exclude_none=True
        )
        if data.module_ref:
            resolve_revision(scoped_project, data.module_ref, "module", data.approved)
        if data.workflow_ref:
            workflow = resolve_revision(scoped_project, data.workflow_ref, "workflow", data.approved)
            if data.module_ref and workflow["module_ref"] != data.module_ref.model_dump(
                mode="json"
            ):
                raise HTTPException(422, "Workflow and module revisions do not match.")
        for ref in data.case_refs:
            case = (
                CaseRevision.objects.filter(
                    project_id=scoped_project, case_id=ref.id, revision=ref.revision
                )
                .values_list("definition", flat=True)
                .first()
            )
            if not case or data.approved and not case["approved"]:
                raise HTTPException(422, "Select an available approved case revision.")
        refs = [(r.id, r.revision) for r in data.case_refs]
        if len(refs) != len(set(refs)):
            raise HTTPException(422, "Select each case revision once.")
        if data.code is not None:
            try:
                payload["digest"] = service.persist_source(scoped_project, data.code)
            except OSError:
                raise HTTPException(
                    503, "Automation source storage is unavailable."
                ) from None
        if (
            head
            and head.definition == payload
            and data.revision in (version, version - 1)
        ):
            return service.view(head)
        if data.revision != version:
            raise HTTPException(
                409, "The catalogue entry changed. Reload its latest revision."
            )
        if head and head.kind != data.kind:
            raise HTTPException(409, "Keep the original entry type when revising it.")
        row = CatalogRevision.objects.create(
            project_id=scoped_project, id=item_id, revision=version + 1,
            kind=data.kind, definition=payload,
        )
        AuditEvent.objects.create(
            project_id=scoped_project, user_id=principal["user_id"],
            action="catalog.approved" if data.approved else "catalog.drafted",
        )
        from .memory_writes import source_changed
        source_changed(scoped_project, data.kind, item_id, row.revision, principal["user_id"])
        return service.view(row)


@endpoint(["GET"], project=True)
def revision(request, response, user, principal, data, project_id, item_id, revision):
    with project_transaction(principal) as scoped_project:
        row = CatalogRevision.objects.filter(
            project_id=scoped_project, id=item_id, revision=revision
        ).first()
        if row is None:
            raise HTTPException(404, "Revision unavailable.")
        return service.view(row)


def query_revision(request):
    try:
        value = int(request.query.get("revision", ""))
        if value < 1:
            raise ValueError()
        return value
    except (ValueError, TypeError):
        raise HTTPException(
            422, "Supply a positive revision query parameter."
        ) from None


@endpoint(["GET"], project=True)
def source(request, response, user, principal, data, project_id, item_id):
    revision = query_revision(request)
    with project_transaction(principal) as scoped_project:
        asset = resolve_revision(
            scoped_project, service.Reference(id=item_id, revision=revision),
            "automation", missing_status=404,
        )
    return service.retained_source(project_id, asset["digest"])


@endpoint(["GET"], project=True)
def selection(request, response, user, principal, data, project_id, item_id):
    """Reopen a saved selection for manual checks. Suite approval remains separate."""
    revision = query_revision(request)
    with project_transaction(principal) as project:
        suite = resolve_revision(
            project, service.Reference(id=item_id, revision=revision), "suite", missing_status=404
        )
        keys = [(ref["id"], ref["revision"]) for ref in suite["case_refs"]]
        if not keys:
            return []
        exact = Q()
        for case_id, version in keys:
            exact |= Q(case_id=case_id, revision=version)
        rows = {
            (str(row.case_id), row.revision): case_view(row)
            for row in CaseRevision.objects.filter(exact, project_id=project)
        }
        if len(rows) != len(keys):
            raise HTTPException(409, "A saved case revision is unavailable.")
        return [rows[key] for key in keys]


@endpoint(["GET"], project=True)
def preview(request, response, user, principal, data, project_id, item_id):
    revision = query_revision(request)
    with project_transaction(principal) as scoped_project:
        resolve = partial(resolve_revision, scoped_project)
        suite = resolve(
            service.Reference(id=item_id, revision=revision), "suite", True, missing_status=404
        )
        items = []
        for ref in suite["case_refs"]:
            row = CaseRevision.objects.filter(
                project_id=scoped_project, case_id=ref["id"], revision=ref["revision"]
            ).first()
            if row is None or not row.definition["approved"]:
                raise HTTPException(409, "A pinned case revision is unavailable.")
            service.validate_case_references(row.definition, resolve)
            items.append(
                {"id": str(row.case_id), "revision": row.revision, "definition": row.definition}
            )
    return {"project_id": project_id, "suite": {"id": item_id, "revision": revision}, "items": items}
