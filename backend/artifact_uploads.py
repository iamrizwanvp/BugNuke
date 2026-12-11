"""Restart-safe, checksum-verified artifact upload sessions.

Sessions are private spool files. A blob becomes visible through storage only
after finalize verifies the declared size and SHA-256 digest.
"""
from __future__ import annotations
import hashlib
import json
import os
import time
from pathlib import Path
from uuid import UUID
from .storage import data_root, write_blob

class UploadError(ValueError):
    pass

def _dir(project_id: UUID, session_id: UUID) -> Path:
    path = data_root / "upload-spool" / str(project_id) / str(session_id)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path

def begin(project_id: UUID, session_id: UUID, *, size: int, digest: str, mime: str, job_id: str | None = None) -> dict:
    if size < 0 or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest.lower()):
        raise UploadError("Invalid artifact size or SHA-256 digest.")
    directory = _dir(project_id, session_id)
    manifest = directory / "manifest.json"
    if manifest.exists():
        return json.loads(manifest.read_text())
    payload = {"project_id": str(project_id), "session_id": str(session_id), "job_id": job_id, "size": size, "digest": digest.lower(), "mime": mime, "received": 0, "status": "active", "created_at": time.time()}
    (directory / "payload.part").touch(exist_ok=True)
    manifest.write_text(json.dumps(payload, sort_keys=True))
    return payload

def append(project_id: UUID, session_id: UUID, *, offset: int, chunk: bytes) -> dict:
    directory = _dir(project_id, session_id)
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        raise UploadError("Upload session does not exist.")
    manifest = json.loads(manifest_path.read_text())
    if manifest["status"] != "active":
        return manifest
    if offset != manifest["received"] or manifest["received"] + len(chunk) > manifest["size"]:
        raise UploadError("Upload offset does not match the persisted session.")
    with (directory / "payload.part").open("ab") as stream:
        stream.write(chunk)
        stream.flush()
        os.fsync(stream.fileno())
    manifest["received"] += len(chunk)
    manifest_path.write_text(json.dumps(manifest, sort_keys=True))
    return manifest

def artifact(project_id: UUID, session_id: UUID) -> tuple[dict, bytes]:
    directory = _dir(project_id, session_id)
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("status") != "complete":
        raise UploadError("Artifact is not complete.")
    path = data_root / "artifacts" / str(project_id) / manifest["artifact_digest"]
    if not path.exists():
        raise UploadError("Retained artifact is unavailable.")
    return manifest, path.read_bytes()

def purge(project_id: UUID, *, older_than_seconds: int) -> int:
    root = data_root / "upload-spool" / str(project_id)
    removed = 0
    if not root.exists():
        return 0
    cutoff = time.time() - older_than_seconds
    for directory in root.iterdir():
        manifest = directory / "manifest.json"
        try:
            payload = json.loads(manifest.read_text())
        except (OSError, ValueError):
            continue
        if payload.get("status") == "complete" and payload.get("created_at", 0) < cutoff:
            import shutil
            shutil.rmtree(directory, ignore_errors=True)
            removed += 1
    return removed

def finalize(project_id: UUID, session_id: UUID) -> dict:
    directory = _dir(project_id, session_id)
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        raise UploadError("Upload session does not exist.")
    manifest = json.loads(manifest_path.read_text())
    if manifest["status"] == "complete":
        return manifest
    payload = (directory / "payload.part").read_bytes()
    if len(payload) != manifest["size"] or hashlib.sha256(payload).hexdigest() != manifest["digest"]:
        raise UploadError("Artifact checksum or size verification failed.")
    manifest["artifact_digest"] = write_blob("artifacts", project_id, payload)
    manifest["status"] = "complete"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True))
    return manifest
