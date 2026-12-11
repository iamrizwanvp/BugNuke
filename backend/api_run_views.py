import json
from pathlib import Path
from uuid import UUID, uuid4
from backend.api_executor import execute_http, APIExecutionError
from backend.storage import data_root
from backend.errors import HTTPException
from .django_app.identity_views import endpoint, project_transaction

def _root(project_id):
    path = data_root / "api-results" / str(project_id)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path

@endpoint(["POST"], project=True, raw=True, status=201)
def execute(request, response, user, principal, data, project_id):
    try:
        spec = json.loads(request.body)
        with project_transaction(principal, "maintainer", "reviewer", "author"):
            result = execute_http(spec)
            result_id = str(uuid4())
            payload = {"id": result_id, "request": {"method": spec.get("method", "GET"), "url": spec.get("url")}, "result": result}
            (_root(project_id) / f"{result_id}.json").write_text(json.dumps(payload, sort_keys=True))
            return payload
    except APIExecutionError as error:
        raise HTTPException(502, str(error)) from None
    except (ValueError, json.JSONDecodeError):
        raise HTTPException(422, "Invalid API execution request.") from None

@endpoint(["GET"], project=True)
def results(request, response, user, principal, data, project_id):
    with project_transaction(principal):
        return [json.loads(path.read_text()) for path in sorted(_root(project_id).glob("*.json"))]
