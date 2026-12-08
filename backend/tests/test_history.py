"""Regression checks for a migrated, disposable PostgreSQL database."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from backend.app import Case, Observation, record_run, save_case
from backend.db import engine


@unittest.skipUnless(os.environ.get("BUGNUKE_TEST_DB") == "1", "requires a disposable migrated database")
class RevisionHistory(unittest.TestCase):
    def test_duplicate_result_keeps_approved_revision(self):
        case_id, run_id = uuid4(), uuid4()
        case = Case(title="Purchase approval", engine="Web UI", actor="Buyer", given="A draft order",
                    when="Submit order", then="Pending approval", rule="High-value orders require review",
                    source="Fixture policy v1", question="", approved=True)
        try:
            revision = save_case(case_id, case)["revision"]
            observed = Observation(case_id=case_id, revision=revision, environment="Staging",
                                   build="fixture-1", observed="Approved", passed=False)
            with ThreadPoolExecutor(max_workers=2) as pool:
                first, second = pool.map(lambda _: record_run(run_id, observed), range(2))
            self.assertEqual(first, second)
            save_case(case_id, case.model_copy(update={"revision":revision,"approved":False,"then":"Under review"}))
            historical = record_run(run_id, observed)
            self.assertEqual(historical["checks"][0]["expected"], "Pending approval")
            self.assertEqual(historical["businessCase"]["revision"], revision)
            with self.assertRaises(HTTPException) as conflict:
                record_run(run_id, observed.model_copy(update={"passed":True}))
            self.assertEqual(conflict.exception.status_code, 409)
        finally:
            with engine.begin() as conn:
                conn.execute(text("DELETE FROM manual_result WHERE case_id=:case"), {"case":case_id})
                conn.execute(text("DELETE FROM case_revision WHERE case_id=:case"), {"case":case_id})
