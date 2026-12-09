import tempfile
import unittest
from pathlib import Path
from runner.fixture import run_once


class FixtureClientTests(unittest.TestCase):
    def test_lost_completion_response_recovers_terminal_without_repeating(self):
        identity = {
            "project": "project",
            "runner_id": "runner",
            "server": "https://example.invalid",
            "credential": "fixture",
        }
        lease = None
        terminal = False
        completions = 0

        def transport(server, path, body, credential):
            nonlocal lease, terminal, completions
            if path.endswith("/claims"):
                if lease is None:
                    lease = body.copy()
                self.assertEqual(body, lease)
                return {
                    "state": "passed" if terminal else "running",
                    "job_id": "00000000-0000-0000-0000-000000000001",
                    "manifest": {"request": {"adapter": "fixture_noop"}},
                }
            if path.endswith("/renew"):
                return {"state": "running"}
            if path.endswith("/events"):
                return {"contiguous": body["sequence"]}
            completions += 1
            terminal = True
            raise RuntimeError("Simulated lost response")

        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "state"
            with self.assertRaises(RuntimeError):
                run_once(folder, identity, transport)
            self.assertTrue((folder / "fixture-pending.json").exists())
            self.assertEqual(run_once(folder, identity, transport), "passed")
            self.assertEqual(completions, 1)
            self.assertFalse((folder / "fixture-pending.json").exists())
