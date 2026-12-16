"""Exercise project-scoped approval and historical expectations through HTTP."""

import os
import unittest
from unittest.mock import patch
from uuid import uuid4
from django.db import IntegrityError
from backend.django_app.models import MemoryRevision
from support import account
from backend.identity import COOKIE


@unittest.skipUnless(
    os.environ.get("BUGNUKE_TEST_DB") == "1", "requires a disposable migrated database"
)
class WorkspaceAPITests(unittest.TestCase):
    def test_case_to_historical_result(self):
        client, _, project = account()
        prefix = "/api/v1/projects/" + project["id"]
        case_url = prefix + "/cases/" + str(uuid4())
        run_id = str(uuid4())
        run_url = prefix + "/manual-runs/" + run_id
        case = dict(
            title="Approval fixture",
            engine="API",
            actor="Buyer",
            given="A high-value order",
            when="Submit once",
            then="Pending approval",
            rule="Require review",
            source="Policy v1",
            question="Which threshold?",
            approved=True,
        )
        self.assertEqual(client.get("/api/v1/health/ready").status_code, 200)
        self.assertEqual(client.put(case_url, json=case).status_code, 422)
        case.update(approved=False)
        case["custom_columns"] = [
            {"name": "Priority", "value": "High"},
            {"name": " priority ", "value": "Low"},
        ]
        self.assertEqual(client.put(case_url, json=case).status_code, 422)
        case["custom_columns"].pop()
        self.assertEqual(client.put(case_url, json=case).json()["revision"], 1)
        observation = dict(
            case_id=case_url.split("/")[-1],
            revision=1,
            environment="Staging",
            build="fixture",
            observed="Approved",
            passed=False,
        )
        self.assertEqual(client.put(run_url, json=observation).status_code, 409)
        case.update(question="", approved=True, revision=1)
        self.assertEqual(client.put(case_url, json=case).json()["revision"], 2)
        observation["revision"] = 2
        with patch.object(MemoryRevision.objects, "create", side_effect=IntegrityError):
            self.assertEqual(client.put(run_url, json=observation).status_code, 500)
        self.assertEqual(client.get(prefix + "/workspace").json()["runs"], [])
        self.assertNotIn(
            "run.recorded", [entry["action"] for entry in client.get(prefix + "/audit").json()]
        )
        result = client.put(run_url, json=observation)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(client.put(run_url, json=observation).json(), result.json())
        self.assertEqual(
            client.put(run_url, json={**observation, "passed": True}).status_code, 409
        )
        self.assertEqual(
            client.put(case_url, json={**case, "rule": "stale"}).status_code, 409
        )
        case.update(revision=2, approved=False, then="New expectation")
        case["custom_columns"][0]["value"] = "Low"
        self.assertEqual(client.put(case_url, json=case).json()["revision"], 3)
        history = client.get(case_url + "/revisions")
        self.assertEqual(history.status_code, 200)
        self.assertEqual([case["revision"] for case in history.json()], [3, 2, 1])
        self.assertEqual(history.json()[1]["then"], "Pending approval")
        self.assertEqual([c["custom_columns"][0]["value"] for c in history.json()],
                         ["Low", "High", "High"])
        from starlette.testclient import TestClient
        from backend.django_app.asgi import application as app

        fresh = TestClient(app, base_url="http://localhost")
        fresh.cookies.set(COOKIE, client.cookies.get(COOKIE))
        saved = next(
            r
            for r in fresh.get(prefix + "/workspace").json()["runs"]
            if r["id"] == "MAN-" + run_id
        )
        self.assertEqual(saved["checks"][0]["expected"], "Pending approval")
        self.assertEqual(saved["businessCase"]["revision"], 2)
        self.assertIn('name="bugnuke-api"', fresh.get("/").text)
