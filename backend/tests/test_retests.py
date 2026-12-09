import os
import unittest
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from support import account


@unittest.skipUnless(
    os.environ.get("BUGNUKE_TEST_DB") == "1", "requires a disposable migrated database"
)
class RetestTests(unittest.TestCase):
    def test_failure_evidence_defect_and_passing_fix_keep_lineage(self):
        client, _, project = account()
        path = "/api/v1/projects/" + project["id"]
        cid, rid, did = str(uuid4()), str(uuid4()), str(uuid4())
        case = dict(
            title="Order approval",
            engine="API",
            actor="Buyer",
            given="Draft",
            when="Submit",
            then="Pending",
            rule="Require review",
            source="Policy v1",
            question="",
            approved=True,
            steps=[
                {"actor": "Buyer", "action": "Submit order", "expected": "Saved"},
                {"actor": "Buyer", "action": "Reopen order", "expected": "Pending"},
            ],
        )
        self.assertEqual(client.put(path + "/cases/" + cid, json=case).status_code, 200)
        result = dict(
            case_id=cid,
            revision=1,
            environment="Staging",
            build="build-1",
            observed="Step checks recorded",
            passed=False,
            checks=[
                {"observed": "Saved", "passed": True},
                {"observed": "Approved", "passed": False},
            ],
        )
        failed = client.put(path + "/manual-runs/" + rid, json=result)
        self.assertEqual(failed.status_code, 200, failed.text)
        self.assertEqual(len(failed.json()["checks"]), 2)
        defect_path = path + "/defects/" + did
        draft = {"source_run_id": rid, "title": "Order bypasses approval"}
        defect = client.put(defect_path, json=draft)
        self.assertEqual(defect.status_code, 200, defect.text)
        self.assertEqual(client.put(defect_path, json=draft).json(), defect.json())
        self.assertEqual(
            client.post(
                path + "/defects/" + did + "/review",
                json={"revision": 1, "state": "open"},
            ).status_code,
            200,
        )
        stale_review = client.post(
            defect_path + "/review", json={"revision": 1, "state": "rejected"}
        )
        self.assertEqual(stale_review.status_code, 409)
        self.assertEqual(stale_review.json()["detail"], "Defect changed. Review its current revision.")
        eid = str(uuid4())
        content = b"\x89PNG\r\n\x1a\nfixture"
        evidence = client.put(
            path + "/runs/" + rid + "/evidence/" + eid,
            content=content,
            headers={"content-type": "image/png"},
        )
        self.assertEqual(evidence.status_code, 200, evidence.text)
        listing = client.get(path + "/runs/" + rid + "/evidence")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json(), [evidence.json()])
        self.assertEqual(
            client.put(
                path + "/runs/" + rid + "/evidence/" + eid,
                content=content,
                headers={"content-type": "image/png"},
            ).json(),
            evidence.json(),
        )
        self.assertEqual(
            client.get(path + "/evidence/" + eid + "/content").content, content
        )
        self.assertEqual(
            client.put(
                path + "/runs/" + rid + "/evidence/" + eid,
                content=content + b"different",
                headers={"content-type": "image/png"},
            ).status_code,
            409,
        )
        self.assertEqual(
            client.put(
                path + "/runs/" + rid + "/evidence/" + str(uuid4()),
                content=b"bad",
                headers={"content-type": "image/png"},
            ).status_code,
            422,
        )
        body = {
            "mode": "verify_fix",
            "environment": "Staging",
            "build": "build-2",
            "defect_id": did,
        }
        stale = client.post(path + "/runs/" + rid + "/retest-preview", json=body).json()
        case.update(revision=1, then="Pending approval")
        case["steps"][1]["expected"] = "Pending approval"
        self.assertEqual(client.put(path + "/cases/" + cid, json=case).status_code, 200)
        self.assertEqual(
            client.put(
                path + "/manual-runs/" + str(uuid4()),
                json={**result, "build": "build-2", "preview_token": stale["token"]},
            ).status_code,
            409,
        )
        environment = {"name": "Staging", "base_url": "https://first.example.invalid"}
        self.assertEqual(client.put(path + "/environments", json=environment).status_code, 200)
        preview_path = path + "/runs/" + rid + "/retest-preview"
        outdated_environment = client.post(preview_path, json=body)
        self.assertEqual(outdated_environment.status_code, 200, outdated_environment.text)
        self.assertEqual(outdated_environment.json()["manifest"]["environment_revision"], 1)
        self.assertEqual(
            client.put(
                path + "/environments",
                json={**environment, "revision": 1, "base_url": "https://second.example.invalid"},
            ).status_code,
            200,
        )
        stale_start = client.post(
            path + "/runs/" + rid + "/retest-start",
            json={"preview_token": outdated_environment.json()["token"], "run_id": str(uuid4())},
        )
        self.assertEqual(stale_start.status_code, 409)
        self.assertEqual(
            stale_start.json()["detail"], "Environment settings changed. Review a new preview."
        )
        reproduce = client.post(
            path + "/runs/" + rid + "/retest-preview",
            json={**body, "mode": "reproduce"},
        ).json()
        self.assertEqual(reproduce["selected_case"]["revision"], 1)
        self.assertEqual(reproduce["selected_case"]["steps"][1]["expected"], "Pending")
        replay_id = str(uuid4())
        start_path = path + "/runs/" + rid + "/retest-start"
        start_body = {"preview_token": reproduce["token"], "run_id": replay_id}
        self.assertEqual(client.post(start_path, json=start_body).status_code, 200)
        self.assertEqual(client.post(start_path, json=start_body).status_code, 200)
        self.assertEqual(
            client.post(
                start_path, json={**start_body, "run_id": str(uuid4())}
            ).status_code,
            409,
        )
        self.assertEqual(
            client.post(
                start_path,
                json={"preview_token": stale["token"], "run_id": str(uuid4())},
            ).status_code,
            409,
        )
        # A manual session may outlast the preview window after a valid start.
        with patch("backend.django_app.result_writes.datetime") as clock:
            clock.now.return_value = datetime.now(timezone.utc) + timedelta(hours=1)
            replayed = client.put(
                path + "/manual-runs/" + replay_id,
                json={
                    **result,
                    "build": "build-2",
                    "preview_token": reproduce["token"],
                },
            )
            self.assertEqual(replayed.status_code, 200, replayed.text)
        fix = client.post(path + "/runs/" + rid + "/retest-preview", json=body).json()
        good = {
            **result,
            "revision": 2,
            "build": "build-2",
            "passed": True,
            "preview_token": fix["token"],
            "checks": [
                {"observed": "Saved", "passed": True},
                {"observed": "Pending approval", "passed": True},
            ],
        }
        fix_id = str(uuid4())
        recorded = client.put(path + "/manual-runs/" + fix_id, json=good)
        self.assertEqual(recorded.status_code, 200, recorded.text)
        self.assertEqual(recorded.json()["context"]["source_run_id"], rid)
        self.assertEqual(
            client.put(path + "/manual-runs/" + fix_id, json=good).json(),
            recorded.json(),
        )
        self.assertEqual(
            client.put(path + "/manual-runs/" + str(uuid4()), json=good).status_code,
            409,
        )
        self.assertEqual(
            client.post(
                path + "/defects/" + did + "/review",
                json={"revision": 2, "state": "closed"},
            ).status_code,
            409,
        )
        self.assertEqual(
            client.post(
                path + "/defects/" + did + "/review",
                json={
                    "revision": 2,
                    "state": "verified",
                    "verification_run_id": fix_id,
                },
            ).status_code,
            200,
        )
        self.assertEqual(
            client.post(
                path + "/defects/" + did + "/review",
                json={"revision": 3, "state": "closed"},
            ).status_code,
            200,
        )
        runs = client.get(path + "/workspace").json()["runs"]
        defects = client.get(path + "/defects")
        self.assertEqual(defects.status_code, 200)
        self.assertEqual(
            [(entry["id"], entry["revision"], entry["state"]) for entry in defects.json()],
            [(did, 4, "closed")],
        )
        history = client.get(path + "/defects/" + did + "/revisions")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(
            [(entry["revision"], entry["state"]) for entry in history.json()],
            [(4, "closed"), (3, "verified"), (2, "open"), (1, "draft")],
        )
        self.assertEqual(len(runs), 3)
        original = next(r for r in runs if r["id"] == "MAN-" + rid)
        self.assertFalse(original["checks"][1]["passed"])
        self.assertEqual(original["checks"][1]["expected"], "Pending")
        other, _, other_project = account()
        other_path = "/api/v1/projects/" + other_project["id"]
        self.assertEqual(other.get(other_path + "/defects").json(), [])
        self.assertEqual(other.get(other_path + "/defects/" + did + "/revisions").status_code, 404)
        self.assertEqual(
            other.get(path + "/evidence/" + eid + "/content").status_code, 404
        )
