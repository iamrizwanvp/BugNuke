import os
import unittest
from uuid import uuid4
from fastapi.testclient import TestClient
from backend.app import app
from support import account


@unittest.skipUnless(
    os.environ.get("BUGNUKE_TEST_DB") == "1", "requires disposable migrated database"
)
class ExecutionTests(unittest.TestCase):
    def test_pinned_admission_replay_cancel_and_scope(self):
        client, _, project = account()
        path = "/api/v1/projects/" + project["id"]
        cid, jid = str(uuid4()), str(uuid4())
        case = dict(
            title="Queue fixture",
            engine="API",
            actor="Buyer",
            given="Draft",
            when="Submit",
            then="Pending",
            rule="Review required",
            source="Policy",
            question="",
            approved=True,
        )
        self.assertEqual(client.put(path + "/cases/" + cid, json=case).status_code, 200)
        token = client.post(path + "/runners/pairing-tokens", json={}).json()["token"]
        agent = TestClient(app, base_url="http://localhost")
        identity = agent.post(
            path + "/runners/pair",
            json=dict(
                token=token,
                instance_id=str(uuid4()),
                name="Queue fixture",
                protocol=1,
                platform="linux",
            ),
        ).json()
        agent.post(
            path + "/runners/" + identity["runner_id"] + "/hello",
            json=dict(protocol=1, platform="linux", capabilities=["fixture_noop"]),
            headers={"authorization": "Bearer " + identity["credential"]},
        )
        request = dict(
            case_id=cid,
            revision=1,
            runner_id=identity["runner_id"],
            environment="Staging",
            build="fixture-v1",
            adapter="fixture_noop",
        )
        url = path + "/execution/jobs/" + jid
        admitted = client.put(url, json=request)
        self.assertEqual(admitted.status_code, 202, admitted.text)
        self.assertEqual(client.put(url, json=request).json(), admitted.json())
        self.assertEqual(
            client.put(url, json={**request, "build": "changed"}).status_code, 409
        )
        case.update(revision=1, then="New approved expectation")
        client.put(path + "/cases/" + cid, json=case)
        self.assertEqual(
            client.get(path + "/execution/jobs").json()[0]["manifest"]["case"]["then"],
            "Pending",
        )
        other, _, _ = account()
        self.assertEqual(other.get(path + "/execution/jobs").status_code, 404)
        self.assertEqual(
            agent.get(
                path + "/execution/jobs",
                headers={"authorization": "Bearer " + identity["credential"]},
            ).status_code,
            401,
        )
        cancelled = client.post(url + "/cancel", json={})
        self.assertEqual(cancelled.json()["state"], "cancelled")
        self.assertEqual(client.put(url, json=request).json()["state"], "cancelled")
        self.assertEqual(
            client.put(
                path + "/execution/jobs/" + str(uuid4()),
                json={**request, "adapter": "web_playwright"},
            ).status_code,
            422,
        )
