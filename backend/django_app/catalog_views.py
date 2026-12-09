"""Django transport for reviewed catalog and suite history."""

from backend.errors import HTTPException
from backend import catalog as service
from .identity_views import endpoint


@endpoint(["GET"], project=True)
def catalog(request, response, user, principal, data, project_id):
    return service.catalog(project_id, principal)


@endpoint(["PUT"], service.Definition, project=True)
def save(request, response, user, principal, data, project_id, item_id):
    return service.save(project_id, item_id, data, principal)


@endpoint(["GET"], project=True)
def revision(request, response, user, principal, data, project_id, item_id, revision):
    return service.revision(project_id, item_id, revision, principal)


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
