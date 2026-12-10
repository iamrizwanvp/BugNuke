import os
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from starlette.testclient import TestClient
from backend.django_app.asgi import application as app
from backend.db import engine
from backend.identity import set_scope
from backend.reconcile_worker import sweep_once
from sqlalchemy import text
from support import account


@unittest.skipUnless(
    os.environ.get("BUGNUKE_TEST_DB") == "1", "requires disposable migrated database"
)
class ExecutionTests(unittest.TestCase):
    def test_reconcile_fences_expired_lease_without_replay(self):
        client, _, project = account()
        path = "/api/v1/projects/" + project["id"]
        cid, jid = str(uuid4()), str(uuid4())
        case = dict(title="Reconcile", engine="API", actor="Buyer", given="Draft", when="Submit", then="Pending", rule="Review", source="Policy", question="", approved=True)
        self.assertEqual(client.put(path + "/cases/" + cid, json=case).status_code, 200)
        token = client.post(path + "/runners/pairing-tokens", json={}).json()["token"]
        agent = TestClient(app, base_url="http://localhost")
        identity = agent.post(path + "/runners/pair", json=dict(token=token, instance_id=str(uuid4()), name="Reconcile", protocol=1, platform="linux")).json()
        headers = {"authorization": "Bearer " + identity["credential"]}
        agent.post(path + "/runners/" + identity["runner_id"] + "/hello", json=dict(protocol=1, platform="linux", capabilities=["fixture_noop"]), headers=headers)
        request = dict(case_id=cid, revision=1, runner_id=identity["runner_id"], environment="Staging", build="fixture", adapter="fixture_noop")
        self.assertEqual(client.put(path + "/execution/jobs/" + jid, json=request).status_code, 202)
        lease = {"claim_id": str(uuid4()), "lease_token": "reconcile-token-0123456789abcdef"}
        runner_path = path + "/runners/" + identity["runner_id"]
        with patch("backend.leases.now", side_effect=[datetime.now(timezone.utc), datetime.now(timezone.utc) - timedelta(minutes=6), datetime.now(timezone.utc) - timedelta(minutes=6)]):
            self.assertEqual(agent.post(runner_path + "/claims", json=lease, headers=headers).status_code, 200)
        result = client.post(path + "/execution/reconcile", json={})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["timed_out"], 1)
        self.assertFalse(result.json()["execution_enabled"])
        self.assertEqual(agent.post(runner_path + "/claims", json=lease, headers=headers).json()["state"], "timed_out")
        retry_id = str(uuid4())
        retry_url = path + "/execution/jobs/" + retry_id + "/retry"
        self.assertEqual(client.post(path + "/execution/jobs/" + jid + "/retry", json={"job_id": jid}).status_code, 409)
        retried = client.post(retry_url, json={"job_id": jid})
        self.assertEqual(retried.status_code, 200, retried.text)
        self.assertEqual(retried.json()["generation"], 2)
        self.assertEqual(retried.json()["retry_of"], jid)
        self.assertEqual(client.post(retry_url, json={"job_id": jid}).json(), retried.json())
        self.assertEqual(client.post(path + "/execution/jobs/" + str(uuid4()) + "/retry", json={"job_id": jid}).status_code, 409)
        next_lease = {**lease, "claim_id": str(uuid4())}
        assigned = agent.post(runner_path + "/claims", json=next_lease, headers=headers)
        self.assertEqual(assigned.status_code, 200, assigned.text)
        self.assertEqual(assigned.json()["job_id"], retry_id)
        self.assertEqual(assigned.json()["generation"], 2)
        with engine.begin() as conn:
            set_scope(conn, project["id"])
            conn.execute(
                text("UPDATE execution_job SET lease_expires_at=now()-interval '1 second' WHERE id=:id"),
                {"id": retry_id},
            )
        self.assertGreaterEqual(sweep_once(), 1)
        self.assertEqual(sweep_once(), 0)
        jobs = client.get(path + "/execution/jobs").json()
        self.assertEqual(next(job for job in jobs if job["id"] == retry_id)["state"], "timed_out")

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

        # Run a fresh synthetic job through its bounded lease.
        jid2 = str(uuid4())
        self.assertEqual(
            client.put(path + "/execution/jobs/" + jid2, json=request).status_code, 202
        )
        runner_path = path + "/runners/" + identity["runner_id"]
        headers = {"authorization": "Bearer " + identity["credential"]}
        lease = {
            "claim_id": str(uuid4()),
            "lease_token": "fixture-opaque-token-0123456789abcdef",
        }
        claimed = agent.post(runner_path + "/claims", json=lease, headers=headers)
        self.assertEqual(claimed.status_code, 200, claimed.text)
        self.assertEqual(claimed.json()["job_id"], jid2)
        self.assertEqual(
            agent.post(runner_path + "/claims", json=lease, headers=headers).json(),
            claimed.json(),
        )
        endpoint = runner_path + "/jobs/" + jid2
        self.assertEqual(
            agent.post(endpoint + "/renew", json=lease, headers=headers).status_code,
            200,
        )
        self.assertEqual(
            agent.post(
                endpoint + "/complete",
                json={
                    **lease,
                    "lease_token": "different-token-0123456789abcdefabcdef",
                    "outcome": "passed",
                    "classification": "fixture_noop",
                },
                headers=headers,
            ).status_code,
            409,
        )
        event2 = {
            **lease,
            "event_id": str(uuid4()),
            "sequence": 2,
            "kind": "fixture_finished",
        }
        event_url = endpoint + "/events"
        self.assertEqual(
            agent.post(event_url, json=event2, headers=headers).json()["contiguous"], 0
        )
        completion = {
            **lease,
            "outcome": "passed",
            "classification": "fixture_noop",
            "final_sequence": 2,
        }
        self.assertEqual(
            agent.post(
                endpoint + "/complete", json=completion, headers=headers
            ).status_code,
            409,
        )
        event1 = {
            **lease,
            "event_id": str(uuid4()),
            "sequence": 1,
            "kind": "fixture_started",
        }
        self.assertEqual(
            agent.post(event_url, json=event1, headers=headers).json()["contiguous"], 2
        )
        self.assertEqual(
            agent.post(event_url, json=event2, headers=headers).status_code, 200
        )
        self.assertEqual(
            agent.post(
                event_url, json={**event2, "kind": "fixture_started"}, headers=headers
            ).status_code,
            409,
        )
        result = agent.post(endpoint + "/complete", json=completion, headers=headers)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(
            agent.post(endpoint + "/complete", json=completion, headers=headers).json(),
            result.json(),
        )
        self.assertEqual(
            agent.post(
                endpoint + "/complete",
                json={**completion, "outcome": "failed"},
                headers=headers,
            ).status_code,
            409,
        )
        self.assertEqual(
            client.post(path + "/execution/jobs/" + jid2 + "/cancel", json={}).json()[
                "state"
            ],
            "passed",
        )

        expired_id = str(uuid4())
        client.put(path + "/execution/jobs/" + expired_id, json=request)
        expired_lease = {**lease, "claim_id": str(uuid4())}
        agent.post(runner_path + "/claims", json=expired_lease, headers=headers)
        with patch(
            "backend.leases.now",
            return_value=datetime.now(timezone.utc) + timedelta(minutes=6),
        ):
            self.assertEqual(
                agent.post(
                    runner_path + "/jobs/" + expired_id + "/renew",
                    json=expired_lease,
                    headers=headers,
                ).status_code,
                409,
            )
            self.assertEqual(
                agent.post(
                    runner_path + "/jobs/" + expired_id + "/complete",
                    json={
                        **expired_lease,
                        "outcome": "passed",
                        "classification": "fixture_noop",
                    },
                    headers=headers,
                ).status_code,
                409,
            )
            replay = agent.post(
                runner_path + "/claims", json=expired_lease, headers=headers
            )
            self.assertEqual(replay.json()["state"], "timed_out")
        cancelled_id = str(uuid4())
        client.put(path + "/execution/jobs/" + cancelled_id, json=request)
        cancelled_lease = {**lease, "claim_id": str(uuid4())}
        agent.post(runner_path + "/claims", json=cancelled_lease, headers=headers)
        client.post(path + "/execution/jobs/" + cancelled_id + "/cancel", json={})
        self.assertEqual(
            agent.post(
                runner_path + "/jobs/" + cancelled_id + "/complete",
                json={
                    **cancelled_lease,
                    "outcome": "passed",
                    "classification": "fixture_noop",
                },
                headers=headers,
            ).status_code,
            409,
        )
