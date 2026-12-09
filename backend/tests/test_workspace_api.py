"""Exercise validation, revision fencing and historical results through HTTP."""
import os
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app import app
from backend.db import engine


@unittest.skipUnless(os.environ.get("BUGNUKE_TEST_DB") == "1", "requires a disposable migrated database")
class WorkspaceAPITests(unittest.TestCase):
    def test_case_to_historical_result(self):
        case_id, run_id = str(uuid4()), str(uuid4())
        case_url, run_url = "/api/v1/cases/" + case_id, "/api/v1/manual-runs/" + run_id
        case = dict(title="API fixture", engine="API", actor="Buyer", given="A high-value order",
                    when="Submit once", then="Pending approval", rule="Require review", source="Policy v1",
                    question="Which threshold?", approved=True)
        try:
            with TestClient(app, base_url="http://localhost") as client:
                self.assertEqual(client.get("/api/v1/health/ready").status_code, 200)
                self.assertEqual(client.put(case_url, json=case).status_code, 422)
                case.update(approved=False)
                self.assertEqual(client.put(case_url, json=case).json()["revision"], 1)
                observation = dict(case_id=case_id, revision=1, environment="Staging",
                                   build="build-fixture", observed="Approved", passed=False)
                self.assertEqual(client.put(run_url, json=observation).status_code, 409)
                case.update(question="", approved=True, revision=1)
                self.assertEqual(client.put(case_url, json=case).json()["revision"], 2)
                observation["revision"] = 2
                first = client.put(run_url, json=observation)
                self.assertEqual(first.status_code, 200)
                self.assertEqual(client.put(run_url, json=observation).json(), first.json())
                self.assertEqual(client.put(run_url, json={**observation, "passed":True}).status_code, 409)
                self.assertEqual(client.put(case_url, json={**case, "rule":"stale edit"}).status_code, 409)
                self.assertEqual(client.put(case_url, json=case, headers={"Origin":"https://other.invalid"}).status_code, 403)
                case.update(revision=2, approved=False, then="Revised expectation")
                self.assertEqual(client.put(case_url, json=case).json()["revision"], 3)
            with TestClient(app, base_url="http://localhost") as fresh_client:
                workspace = fresh_client.get("/api/v1/workspace").json()
                historical = next(r for r in workspace["runs"] if r["id"] == "MAN-" + run_id)
                self.assertEqual(historical["businessCase"]["revision"], 2)
                self.assertEqual(historical["checks"][0]["expected"], "Pending approval")
                html = fresh_client.get("/")
                self.assertEqual(html.status_code, 200)
                self.assertIn('name="bugnuke-api"', html.text)
        finally:
            with engine.begin() as connection:
                connection.execute(text("DELETE FROM manual_result WHERE case_id=:id"), {"id":case_id})
                connection.execute(text("DELETE FROM case_revision WHERE case_id=:id"), {"id":case_id})
