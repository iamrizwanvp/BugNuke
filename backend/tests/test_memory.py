import os
import unittest
from uuid import uuid4
from support import account


@unittest.skipUnless(
    os.environ.get("BUGNUKE_TEST_DB") == "1", "requires a disposable migrated database"
)
class MemoryTests(unittest.TestCase):
    def test_workflow_persistence_and_generation_context(self):
        client, _, project = account()
        path = "/api/v1/projects/" + project["id"]
        source_id, item_id = str(uuid4()), str(uuid4())
        module_id, workflow_id = str(uuid4()), str(uuid4())
        client.put(path + "/catalog/" + module_id, json={"kind":"module", "title":"Sales", "approved":True})
        client.put(path + "/catalog/" + workflow_id, json={"kind":"workflow", "title":"Invoice", "approved":True,
            "module_ref":{"id":module_id,"revision":1}})
        source = client.put(path + "/catalog/" + source_id, json={
            "kind":"requirement", "title":"Invoice", "content":"Invoice retains sale items",
            "workflow_ref":{"id":workflow_id,"revision":1},
            "source":"Reviewed fixture", "approved":True})
        self.assertEqual(source.status_code, 200, source.text)
        payload = dict(title="Create invoice", content="Sales invoice navigation", category="workflow",
            module="Sales", environment="QA", role="Salesperson", steps=["Open Sales", "Create invoice"],
            source={"kind":"requirement", "id":source_id, "revision":source.json()["revision"]})
        saved = client.put(path + "/memory/" + item_id, json=payload)
        self.assertEqual(saved.status_code, 200, saved.text)
        draft = dict(environment="QA",environment_revision=1,engine="Web UI",role="Salesperson",
            feature="Invoice", instructions="Create invoice", business_module="Sales")
        def context():
            response = client.post(path + "/ai/draft-context",json=draft)
            self.assertEqual(response.status_code,200,response.text)
            return response.json()
        self.assertEqual(context()["knowledge"], [])
        confirmed = client.post(path + "/memory/" + item_id + "/review",json={"revision":1,"state":"confirmed"})
        self.assertEqual(confirmed.status_code,200,confirmed.text)
        result=context()
        self.assertEqual(result["knowledge"][0]["steps"], payload["steps"])
        self.assertEqual(result["knowledge"][0]["revision"], 2)
        self.assertEqual(result["rules"], [])
        draft["role"]="Accountant"
        self.assertEqual(context()["knowledge"], [])

    def test_review_supersession_and_observation_deduplication(self):
        client, email, project = account()
        path = "/api/v1/projects/" + project["id"]

        def catalog(kind, **fields):
            id = str(uuid4())
            r = client.put(
                path + "/catalog/" + id,
                json={"kind": kind, "title": kind, "approved": True, **fields},
            )
            self.assertEqual(r.status_code, 200, r.text)
            return {"id": id, "revision": r.json()["revision"]}

        module = catalog("module")
        workflow = catalog("workflow", module_ref=module)
        requirement = catalog(
            "requirement",
            workflow_ref=workflow,
            content="Approvals are required",
            source="Policy v1",
        )
        source = {"kind": "requirement", **requirement}

        def proposal(content, supersedes=None):
            id = str(uuid4())
            payload = {
                "title": "Approval rule",
                "content": content,
                "category": "business_rule",
                "source": source,
            }
            if supersedes:
                payload["supersedes"] = supersedes
            r = client.put(path + "/memory/" + id, json=payload)
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()

        initial = proposal("Initial rule")
        self.assertEqual(client.get(path + "/memory").json(), [])
        confirmed = client.post(
            path + "/memory/" + initial["id"] + "/review",
            json={"revision": 1, "state": "confirmed"},
        )
        self.assertEqual(confirmed.status_code, 200, confirmed.text)
        self.assertEqual(
            client.post(
                path + "/memory/" + initial["id"] + "/review",
                json={"revision": 1, "state": "confirmed"},
            ).json(),
            confirmed.json(),
        )
        self.assertEqual(len(client.get(path + "/memory").json()), 1)
        previous = {"id": initial["id"], "revision": 2}
        rival1 = proposal("Updated rule", previous)
        rival2 = proposal("Rival rule", previous)
        self.assertEqual(
            client.post(
                path + "/memory/" + rival1["id"] + "/review",
                json={"revision": 1, "state": "confirmed"},
            ).status_code,
            200,
        )
        self.assertEqual(
            client.post(
                path + "/memory/" + rival2["id"] + "/review",
                json={"revision": 1, "state": "confirmed"},
            ).status_code,
            409,
        )
        self.assertEqual(
            client.post(
                path + "/memory/" + rival2["id"] + "/review",
                json={"revision": 1, "state": "rejected"},
            ).status_code,
            200,
        )
        self.assertEqual(
            client.get(path + "/memory").json()[0]["content"], "Updated rule"
        )
        self.assertEqual(client.get(path + "/memory?q=Initial").json(), [])
        self.assertEqual(
            len(client.get(path + "/memory/" + initial["id"] + "/revisions").json()), 3
        )
        case_id, run_id = str(uuid4()), str(uuid4())
        case = dict(
            title="Approved case",
            engine="API",
            actor="Buyer",
            given="Draft",
            when="Submit",
            then="Pending",
            rule="Review",
            source="Policy v1",
            approved=True,
            question="",
        )
        self.assertEqual(
            client.put(path + "/cases/" + case_id, json=case).status_code, 200
        )
        run = dict(
            case_id=case_id,
            revision=1,
            environment="Staging",
            build="test-2",
            observed="Approved",
            passed=False,
        )
        self.assertEqual(
            client.put(path + "/manual-runs/" + run_id, json=run).status_code, 200
        )
        self.assertEqual(
            client.put(path + "/manual-runs/" + run_id, json=run).status_code, 200
        )
        observed = client.get(path + "/memory?state=observed").json()
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0]["source"]["id"], run_id)
        self.assertEqual(
            client.post(
                path + "/memory/" + observed[0]["id"] + "/review",
                json={"revision": 1, "state": "confirmed"},
            ).status_code,
            409,
        )
        other, _, _ = account()
        self.assertEqual(other.get(path + "/memory").status_code, 404)
