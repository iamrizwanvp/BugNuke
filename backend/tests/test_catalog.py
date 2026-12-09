import os
import unittest
from uuid import uuid4
from support import account


@unittest.skipUnless(
    os.environ.get("BUGNUKE_TEST_DB") == "1", "requires a disposable migrated database"
)
class CatalogTests(unittest.TestCase):
    def test_case_suite_and_retained_source_are_pinned(self):
        client, _, project = account()
        prefix = "/api/v1/projects/" + project["id"]

        def save(kind, **fields):
            id = str(uuid4())
            response = client.put(
                prefix + "/catalog/" + id,
                json={
                    "kind": kind,
                    "title": kind + " fixture",
                    "approved": True,
                    **fields,
                },
            )
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()

        def ref(value):
            return {"id": value["id"], "revision": value["revision"]}

        module = save("module")
        workflow = save("workflow", module_ref=ref(module))
        rule = save(
            "requirement",
            workflow_ref=ref(workflow),
            content="Orders need approval",
            source="Confirmed policy v1",
        )
        data = save("dataset", rows=[{"order": "QA-1", "total": "50001.00"}])
        asset = save(
            "automation", engine="API", code="# Reviewed fixture source\nassert True\n"
        )
        source = client.get(prefix + "/catalog/" + asset["id"] + "/source?revision=1")
        self.assertEqual(source.status_code, 200)
        self.assertIn("Reviewed fixture", source.json()["code"])
        self.assertEqual(
            client.get(prefix + "/catalog/" + asset["id"] + "/source?revision=2").status_code,
            404,
        )
        case_id = str(uuid4())
        case = dict(
            title="Pinned test",
            engine="API",
            actor="Buyer",
            given="Draft",
            when="Submit",
            then="Pending",
            rule="Orders need approval",
            source="Confirmed policy v1",
            question="",
            approved=True,
            module_ref=ref(module),
            workflow_ref=ref(workflow),
            requirement_ref=ref(rule),
            dataset_ref=ref(data),
            automation_ref=ref(asset),
        )
        response = client.put(prefix + "/cases/" + case_id, json=case)
        self.assertEqual(response.status_code, 200, response.text)
        suite = save("suite", case_refs=[{"id": case_id, "revision": 1}])
        # Editing heads leaves the original requirement and suite inputs available.
        changed = {k: v for k, v in rule.items() if k != "id"}
        changed["content"] = "Changed expectation"
        changed = client.put(prefix + "/catalog/" + rule["id"], json=changed)
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(changed.json()["revision"], 2)
        heads = client.get(prefix + "/catalog")
        self.assertEqual(heads.status_code, 200)
        self.assertEqual(
            [item for item in heads.json() if item["id"] == rule["id"]],
            [changed.json()],
        )
        manifest = client.get(prefix + "/suites/" + suite["id"] + "/preview?revision=1")
        self.assertEqual(manifest.status_code, 200, manifest.text)
        self.assertEqual(
            manifest.json()["items"][0]["definition"]["requirement_ref"]["revision"], 1
        )
        self.assertEqual(
            client.get(prefix + "/catalog/" + rule["id"] + "/revisions/1").json()[
                "content"
            ],
            "Orders need approval",
        )
        self.assertEqual(
            client.put(
                prefix + "/cases/" + str(uuid4()), json={**case, "engine": "Web UI"}
            ).status_code,
            422,
        )
        other, _, foreign = account()
        self.assertEqual(other.get(prefix + "/catalog").status_code, 404)
        self.assertEqual(
            other.get(
                "/api/v1/projects/"
                + foreign["id"]
                + "/catalog/"
                + rule["id"]
                + "/revisions/1"
            ).status_code,
            404,
        )
        self.assertEqual(
            client.get(prefix + "/cases/" + case_id + "/revisions").json()[0][
                "revision"
            ],
            1,
        )
        # Cross-project links cannot bypass catalogue scope.
        altered = {**case, "requirement_ref": {"id": str(uuid4()), "revision": 1}}
        self.assertEqual(
            client.put(prefix + "/cases/" + str(uuid4()), json=altered).status_code, 422
        )
