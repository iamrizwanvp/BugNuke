import json
from uuid import UUID, uuid4
from django.http import JsonResponse
from backend.api_assets import save, list_assets
from backend.api_import import APIImportError
from .identity_views import endpoint, project_transaction
from backend.errors import HTTPException

@endpoint(["GET"], project=True)
def assets(request, response, user, principal, data, project_id):
    with project_transaction(principal):
        return list_assets(project_id)

@endpoint(["POST"], project=True, raw=True, status=201)
def import_asset(request, response, user, principal, data, project_id):
    try:
        source = json.loads(request.body)
        if not isinstance(source, dict):
            raise ValueError
        with project_transaction(principal, "maintainer", "reviewer", "author"):
            return save(project_id, UUID(request.headers.get("X-Asset-ID", str(uuid4()))), source)
    except (ValueError, APIImportError) as error:
        raise HTTPException(422, str(error) or "Invalid API contract source.") from None
