import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from starlette.testclient import TestClient
from backend.django_app.asgi import application as app
from backend.identity import COOKIE
from support import account


@unittest.skipUnless(
    os.environ.get("BUGNUKE_TEST_DB") == "1", "requires a disposable migrated database"
)
class RevisionHistory(unittest.TestCase):
    def test_concurrent_result_is_recorded_once(self):
        owner, _, project = account()
        prefix = "/api/v1/projects/" + project["id"]
        case_id, run_id = str(uuid4()), str(uuid4())
        case = dict(
            title="Approval",
            engine="Web UI",
            actor="Buyer",
            given="Draft",
            when="Submit",
            then="Pending",
            rule="Requires approval",
            source="Policy v1",
            question="",
            approved=True,
        )
        self.assertEqual(
            owner.put(prefix + "/cases/" + case_id, json=case).status_code, 200
        )
        data = dict(
            case_id=case_id,
            revision=1,
            environment="Staging",
            build="fixture",
            observed="Approved",
            passed=False,
        )

        def send(_):
            client = TestClient(app, base_url="http://localhost")
            client.cookies.set(COOKIE, owner.cookies.get(COOKIE))
            client.headers["x-csrf-token"] = owner.headers["x-csrf-token"]
            response = client.put(prefix + "/manual-runs/" + run_id, json=data)
            self.assertEqual(response.status_code, 200)
            return response.json()

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(send, range(2))
        self.assertEqual(first, second)
        runs = owner.get(prefix + "/workspace").json()["runs"]
        self.assertEqual(sum(r["id"] == "MAN-" + run_id for r in runs), 1)
