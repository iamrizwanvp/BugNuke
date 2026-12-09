import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from backend.storage import storage_status


class StorageTests(unittest.TestCase):
    def test_probe_leaves_no_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "private"
            with patch("backend.storage.data_root", path), patch("backend.storage.minimum_free_bytes", 0):
                self.assertEqual(storage_status(), "ready")
                self.assertEqual(list(path.iterdir()), [])
                self.assertEqual(path.stat().st_mode & 0o777, 0o700)

    def test_full_disk_and_permission_failure_are_unready(self):
        with tempfile.TemporaryDirectory() as folder, patch("backend.storage.data_root", Path(folder)):
            with patch("backend.storage.shutil.disk_usage", return_value=SimpleNamespace(free=0)):
                self.assertEqual(storage_status(), "low_space")
            with patch("backend.storage.tempfile.TemporaryFile", side_effect=PermissionError("private-path")):
                self.assertEqual(storage_status(), "unavailable")
