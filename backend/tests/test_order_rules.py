import os
import unittest
from uuid import uuid4

from support import account

from backend.order_rules import OrderPolicy


class OrderTests(unittest.TestCase):
    def test_strict_minor_units(self):
        for bad in (0, -1, 1.1, True, "50"):
            with self.assertRaises(ValueError):
                OrderPolicy(role="Clerk", threshold_paise=bad, equality="Pending")

    @unittest.skipUnless(
        os.environ.get("BUGNUKE_TEST_DB") == "1", "disposable database"
    )
    def test_two_projects_and_approval_guard(self):
        def setup(equality):
            client, _, project = account()
            base = "/api/v1/projects/" + project["id"]

            def create(kind, **args):
                result = client.put(
                    base + "/catalog/" + str(uuid4()),
                    json={
                        "kind": kind,
                        "title": kind,
                        "approved": True,
                        **args,
                    },
                )
                self.assertEqual(result.status_code, 200, result.text)
                return {"id": result.json()["id"], "revision": 1}

            module = create("module")
            flow = create("workflow", module_ref=module)
            policy = {
                "role": "Clerk",
                "threshold_paise": 5000000,
                "equality": equality,
                "reserve_on_release": True,
                "no_posting": True,
            }
            body = {
                "workflow_ref": flow,
                "source": "Order policy",
                "order_policy": policy,
            }
            req = create("requirement", **body)
            return client, base, create, body, "/catalog/" + req["id"]

        a, path, create, body, req = setup("Released")
        b, other, _, _, req_b = setup("Pending")
        preview = "/order-cases?revision=1"
        rows = a.get(path + req + preview).json()
        different = b.get(other + req_b + preview).json()
        self.assertEqual(
            [r["status"] for r in rows], ["Released", "Released", "Pending", "Released"]
        )
        self.assertEqual(
            [r["status"] for r in different],
            ["Released", "Pending", "Pending", "Released"],
        )
        self.assertEqual(
            [r["net"] for r in rows],
            ["₹49,999.99", "₹50,000.00", "₹50,000.01", "₹49,900.00"],
        )
        self.assertEqual(rows[-1]["tax"], "₹200.00")
        self.assertEqual(rows, a.get(path + req + preview).json())
        self.assertEqual(b.get(other + req + preview).status_code, 409)
        case = rows[1]["case"].copy()
        url = path + "/cases/" + case.pop("id")
        self.assertIn("Reserved: 3", case["then"])
        self.assertIn("Reserved: 0", different[1]["case"]["then"])
        self.assertEqual(a.put(url, json=case).json()["revision"], 1)
        self.assertEqual(a.put(url, json=case).json()["revision"], 1)
        approved = dict(case, revision=1, approved=True)
        for mutation in [
            {"then": "Order status is Pending."},
            {"steps": [{"action": "Submit", "expected": "An invented success toast"}]},
            {"requirement_ref": None},
        ]:
            self.assertEqual(a.put(url, json={**approved, **mutation}).status_code, 409)
        self.assertEqual(a.put(url, json=approved).json()["revision"], 2)
        body["order_policy"]["equality"] = "Pending"
        conflict = create("requirement", **body)
        changed = a.get(path + req + preview).json()
        self.assertEqual(sum("case" in r for r in changed), 3)
        self.assertIn(conflict["id"], changed[1]["question"])
        self.assertEqual(a.put(url, json=dict(approved, revision=2)).status_code, 409)
        body["order_policy"].update(
            equality="Unknown", reserve_on_release=False, no_posting=False
        )
        revision = a.put(
            path + req,
            json=dict(
                kind="requirement", title="Change", revision=1, approved=True, **body
            ),
        )
        self.assertEqual(revision.status_code, 200)
        self.assertEqual(a.get(path + req + preview).status_code, 409)
        current = a.get(path + req + "/order-cases?revision=2").json()
        self.assertNotIn("case", current[1])
        self.assertEqual(current[0]["case"]["then"], "Order status is Released.")
        self.assertEqual(a.put(url, json=dict(approved, revision=2)).status_code, 409)
        history = a.get(url + "/revisions").json()
        self.assertEqual(len(history), 2)
        self.assertTrue(history[0]["approved"])
        self.assertEqual(history[0]["then"], case["then"])
