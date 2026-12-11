import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from unittest.mock import patch
import pytest
from backend import artifact_uploads, storage

def test_resumable_upload_survives_retry_and_publishes_only_after_checksum():
    payload = b"artifact-data"
    project, session = uuid4(), uuid4()
    with TemporaryDirectory() as root, patch.object(artifact_uploads, "data_root", Path(root)), patch.object(storage, "data_root", Path(root)):
        digest = hashlib.sha256(payload).hexdigest()
        assert artifact_uploads.begin(project, session, size=len(payload), digest=digest, mime="application/octet-stream")["received"] == 0
        assert artifact_uploads.append(project, session, offset=0, chunk=payload[:8])["received"] == 8
        assert artifact_uploads.append(project, session, offset=8, chunk=payload[8:])["received"] == len(payload)
        result = artifact_uploads.finalize(project, session)
        assert result["status"] == "complete"
        assert (Path(root) / "artifacts" / str(project) / digest).read_bytes() == payload
        assert artifact_uploads.finalize(project, session)["status"] == "complete"

def test_wrong_offset_and_checksum_do_not_publish_partial_blob():
    project, session = uuid4(), uuid4()
    with TemporaryDirectory() as root, patch.object(artifact_uploads, "data_root", Path(root)), patch.object(storage, "data_root", Path(root)):
        artifact_uploads.begin(project, session, size=3, digest="0" * 64, mime="application/octet-stream")
        with pytest.raises(artifact_uploads.UploadError):
            artifact_uploads.append(project, session, offset=1, chunk=b"abc")
        artifact_uploads.append(project, session, offset=0, chunk=b"abc")
        with pytest.raises(artifact_uploads.UploadError):
            artifact_uploads.finalize(project, session)
        assert not (Path(root) / "artifacts").exists()

def test_publish_failure_leaves_no_partial_artifact():
    payload = b"atomic-data"
    project, session = uuid4(), uuid4()
    with TemporaryDirectory() as root, patch.object(artifact_uploads, "data_root", Path(root)), patch.object(storage, "data_root", Path(root)):
        digest = hashlib.sha256(payload).hexdigest()
        artifact_uploads.begin(project, session, size=len(payload), digest=digest, mime="application/octet-stream")
        artifact_uploads.append(project, session, offset=0, chunk=payload)
        with patch.object(artifact_uploads, "write_blob", side_effect=OSError("disk full")):
            with pytest.raises(OSError):
                artifact_uploads.finalize(project, session)
        assert not (Path(root) / "artifacts").exists()
