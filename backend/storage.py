"""Private server filesystem used for retained execution artifacts."""

import os
import shutil
import tempfile
from pathlib import Path

data_root = Path(
    os.environ.get("BUGNUKE_DATA_DIR", Path(__file__).resolve().parents[1] / "data")
)
minimum_free_bytes = int(
    os.environ.get("BUGNUKE_MIN_FREE_BYTES", str(64 * 1024 * 1024))
)
if minimum_free_bytes < 0:
    raise ValueError("BUGNUKE_MIN_FREE_BYTES must be nonnegative")


def storage_status():
    try:
        data_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.TemporaryFile(dir=data_root) as probe:
            probe.write(b"bugnuke-health")
            probe.flush()
            os.fsync(probe.fileno())
        return (
            "ready"
            if shutil.disk_usage(data_root).free >= minimum_free_bytes
            else "low_space"
        )
    except OSError:
        return "unavailable"


def blob_path(kind, project_id, digest):
    return data_root / kind / str(project_id) / digest


def write_blob(kind, project_id, content):
    import hashlib

    digest = hashlib.sha256(content).hexdigest()
    destination = blob_path(kind, project_id, digest)
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(name, destination)
        if hasattr(os, "O_DIRECTORY"):
            directory = os.open(destination.parent, os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)
    return digest
