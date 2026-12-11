"""Project-scoped, versioned API contract assets."""
import json
from pathlib import Path
from uuid import UUID
from .api_import import inspect, APIImportError
from .storage import data_root, write_blob

def _root(project_id):
    path = data_root / "api-assets" / str(project_id)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path

def save(project_id: UUID, asset_id: UUID, source: dict) -> dict:
    preview = inspect(source)
    root = _root(project_id)
    revisions = sorted(root.glob(f"{asset_id}-*.json"))
    revision = len(revisions) + 1
    digest = write_blob("api-sources", project_id, json.dumps(source, sort_keys=True).encode())
    result = {"id": str(asset_id), "revision": revision, "digest": digest, "preview": preview}
    (root / f"{asset_id}-{revision}.json").write_text(json.dumps(result, sort_keys=True))
    return result

def list_assets(project_id: UUID) -> list[dict]:
    result = []
    for path in _root(project_id).glob("*.json"):
        result.append(json.loads(path.read_text()))
    return sorted(result, key=lambda item: (item["id"], item["revision"]))

def load(project_id: UUID, asset_id: UUID, revision: int) -> dict:
    path = _root(project_id) / f"{asset_id}-{revision}.json"
    if not path.exists():
        raise KeyError("API asset revision unavailable.")
    return json.loads(path.read_text())
