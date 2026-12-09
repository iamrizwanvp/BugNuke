"""Django transport for reviewed catalog and suite history."""

from django.db.models import F, Window
from django.db.models.functions import RowNumber

from backend.errors import HTTPException
from backend import catalog as service
from .identity_views import endpoint, project_transaction
from .models import CatalogRevision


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
    return service.save(project_id, item_id, data, principal)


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
    return service.source(project_id, item_id, query_revision(request), principal)


@endpoint(["GET"], project=True)
def preview(request, response, user, principal, data, project_id, item_id):
    return service.preview(project_id, item_id, query_revision(request), principal)
