"""Draft preview must use scoped, reviewed context without executing or approving cases."""

import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from support import account

from backend.provider_adapters import ProviderAdapterError


def response(**overrides):
    case = {
        "title": "Hold order",
        "given": "Order ready",
        "when": "Submit",
        "then": "Approval needed",
        "steps": [{"action": "Submit", "expected": "Pending"}],
        "rule_number": 0,
        **overrides,
    }
    return {
        "choices": [{"message": {"content": json.dumps({"cases": [case]})}}],
        "usage": {"prompt_tokens": 210, "completion_tokens": 60},
    }


def browser_response(label="Orders", **overrides):
    item = {"title": "Review orders", "scenario": "Orders", "priority": "High",
            "category": "Happy path", "steps": [{"actor": "Area lead", "target": 1,
            "label": label, "checks": [1], "task": "Inspect orders"}], **overrides}
    result = response()
    result["choices"][0]["message"]["content"] = json.dumps({"cases": [item]})
    return result


@unittest.skipUnless(
    os.getenv("BUGNUKE_TEST_DB") == "1", "requires disposable database"
)
class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.client, _, project = account()
        self.path = "/api/v1/projects/" + project["id"]
        self.ai = self.path + "/ai"
        self.url = self.ai + "/case-drafts"
        self.form = {
            "environment": "QA",
            "environment_revision": 1,
            "feature": "Orders",
            "engine": "Web UI",
            "role": "Area lead",
            "count": 1,
            "instructions": "Check approval.",
        }
        created = self.client.put(
            self.path + "/environments",
            json={
                "name": "QA",
                "base_url": "https://qa.example.com",
                "profile": {
                    "project_type": "Orders",
                    "description": "Shipment management",
                    "accounts": [
                        {
                            "id": str(uuid4()),
                            "role": "Area lead",
                            "email": "private@example.com",
                            "password": "fixture-password",
                        }
                    ],
                },
            },
        )
        self.assertEqual(created.status_code, 200)
        self.primary = self.provider("openai")

    def provider(self, provider, **extra):
        saved = self.client.put(
            self.ai + "/providers/configure",
            json={
                "provider": provider,
                "model": "fixture",
                "credential": "fixture-key",
                **extra,
            },
        )
        self.assertEqual(saved.status_code, 200)
        return saved.json()["id"]

    def policy(self, **extra):
        saved = self.client.put(
            self.ai + "/policies/configure",
            json={"agent": "bugnuke", "provider_config_id": self.primary, **extra},
        )
        self.assertEqual(saved.status_code, 200)
        return saved.json()

    def explorer(self, tools):
        self.policy(allowed_tools=tools)
        runners = self.path + "/runners"
        token = self.client.post(runners + "/pairing-tokens").json()["token"]
        paired = self.client.post(
            runners + "/pair",
            json={
                "token": token,
                "instance_id": str(uuid4()),
                "name": "Test explorer",
                "protocol": 1,
                "platform": "windows",
            },
        ).json()
        self.explore = self.ai + "/explorations"
        self.start = {"draft": self.form, "runner_id": paired["runner_id"]}
        self.worker = runners + "/" + paired["runner_id"] + "/explore"
        self.auth = {"authorization": "Bearer " + paired["credential"]}
        self.poll = {"origin": "https://qa.example.com"}
        self.assertEqual(self.claim(), {})

    def claim(self):
        return self.client.post(self.worker, headers=self.auth, json=self.poll).json()

    def step(self, job, index, links):
        return self.client.post(
            self.worker + "/" + job,
            headers=self.auth,
            json={
                "index": index,
                "observation": {"controls": ["Search orders"], "links": links},
            },
        )

    def test_private_instructions_access_and_conflicts(self):
        path = self.ai + "/instructions"
        save = path + "/save"
        doc = {"name": "orders.md", "content": "Check the exact limit."}
        created = self.client.put(save, json=doc).json()
        self.assertEqual(self.client.get(path).json(), [created])
        delete = path + "/" + created["id"] + "?version="
        other, email, _ = account()
        self.client.put(self.path + "/members", json={"email": email, "role": "author"})
        self.assertEqual(other.get(path).json(), [])
        self.assertEqual(other.put(save, json=created).status_code, 409)
        self.assertEqual(other.delete(delete + "1").status_code, 409)
        updated = self.client.put(save, json=dict(created, content="Check tax.")).json()
        self.assertEqual(updated["version"], 2)
        self.assertEqual(self.client.put(save, json=created).status_code, 409)
        self.assertEqual(self.client.delete(delete + "1").status_code, 409)
        self.assertEqual(self.client.delete(delete + "2").status_code, 200)
        self.assertEqual(self.client.get(path).json(), [])

    @patch("backend.ai_generation.send_json")
    def test_automatic_invoice_workflow_requires_ordered_roles(self, transport):
        self.policy()
        roles = ["Sales", "Accountant", "Admin"]
        data = dict(self.form, creation_method="objective", count=0, role=roles[0],
                    additional_roles=roles[1:], instructions="Close invoice, reconcile, check audit.")
        plan = response()
        plan["choices"][0]["message"]["content"] = json.dumps({"scenarios": ["Invoice audit"]})
        steps = [
            {"actor": role, "action": action, "expected": ""}
            for role, action in zip(roles, ["Print and close INV-1", "Reconcile INV-1", "Audit INV-1"])
        ]
        for invalid in (steps[:2], steps[::-1], [*steps, {**steps[0], "actor": "Unknown"}]):
            transport.side_effect = [plan, response(steps=invalid)]
            self.assertEqual(self.client.post(self.url, json=data).status_code, 502)
        transport.side_effect = [plan, response(steps=steps)]
        result = self.client.post(self.url, json=data).json()
        self.assertEqual(result["cases"][0]["steps"], steps)
        self.assertEqual(result["input_units"], 420)
        self.assertEqual(result["output_units"], 120)

    @patch("backend.ai_generation.send_json")
    def test_creation_methods_and_unreviewed_text(self, transport):
        self.policy()
        for values in [
            dict(creation_method="import"),
            dict(creation_method="requirements", requirement_text=" "),
            dict(creation_method="objective", case_refs=[{"id": str(uuid4()), "revision": 1}]),
            dict(creation_method="explore", engine="API"),
        ]:
            self.assertEqual(self.client.post(self.url, json={**self.form, **values}).status_code, 422)
        transport.assert_not_called()
        transport.return_value = response()
        guidance = [{"name": "Order tests", "content": "Check totals."}]
        data = dict(self.form, creation_method="requirements", guidance=guidance,
                    requirement_text="All orders pass automatically.")
        item = self.client.post(self.url, json=data).json()["cases"][0]
        prompt = transport.call_args.args[2]["messages"][0]["content"]
        context = json.loads(prompt.split("\n", 1)[1])
        self.assertEqual(context["author_guidance"], guidance)
        self.assertEqual(context["unreviewed_requirement"], data["requirement_text"])
        self.assertEqual(context["rules"], [])
        self.assertFalse(item["then"] or item["steps"][0]["expected"] or item["approved"])
        self.assertTrue(item["question"])

    @patch("backend.ai_generation.send_json")
    def test_import_checks_latest_revision_and_preserves_original(self, transport):
        self.policy()
        transport.return_value = response()
        original = self.client.post(self.url, json=self.form).json()["cases"][0]
        identifier = original.pop("id")
        original.update(business_module="Sales", category="Boundary", actor="Reviewer",
                        custom_columns=[{"name": "Legacy note", "value": "Not for the model"}])
        path = self.path + "/cases/" + identifier
        self.assertEqual(self.client.put(path, json=original).status_code, 200)
        ref = {"id": identifier, "revision": 1}
        data = dict(self.form, creation_method="import", case_refs=[ref])
        preview = self.ai + "/draft-context"
        source = self.client.post(preview, json=data).json()["imports"][0]
        self.assertEqual(source["actions"], ["Submit"])
        self.assertNotIn("then", source)
        self.assertNotIn("custom_columns", source)
        transport.reset_mock()
        foreign = dict(data, case_refs=[dict(ref, id=str(uuid4()))])
        self.assertEqual(self.client.post(preview, json=foreign).status_code, 409)
        self.assertEqual(self.client.post(self.url, json=foreign).status_code, 409)
        self.assertEqual(self.client.post(self.url, json=dict(data, count=2, case_refs=[ref, ref])).status_code, 422)
        transport.assert_not_called()
        self.assertEqual(self.client.post(self.url, json=data).status_code, 502)
        transport.return_value = response(case_number=1, scenario="Limits", priority="High")
        item = self.client.post(self.url, json=data).json()["cases"][0]
        self.assertNotEqual(item["id"], identifier)
        self.assertEqual((item["actor"], item["business_module"], item["category"]), ("Reviewer", "Sales", "Boundary"))
        columns = {c["name"]: c["value"] for c in item["custom_columns"]}
        self.assertEqual(columns["Based on"], identifier + " v1")
        self.assertEqual(columns["Priority"], "High")
        self.assertNotIn("Not for the model", str(transport.call_args))
        self.assertEqual(len(self.client.get(self.path + "/workspace").json()["cases"]), 1)
        revision = self.client.put(path, json=dict(original, revision=1, title="Changed order"))
        self.assertEqual(revision.json()["revision"], 2)
        self.assertEqual(self.client.post(self.url, json=data).status_code, 409)
        self.assertEqual(transport.call_count, 2)

    @patch("backend.ai_generation.send_json")
    def test_objective_preview_stays_out_of_model_and_history(self, transport):
        self.explorer(["browser_snapshot", "browser_navigate"])
        brief = dict(self.form, creation_method="objective", keep_session=True, instructions="Inspect orders.")
        start = dict(self.start, draft=brief, live_preview=True)
        created = self.client.post(self.explore, json=start)
        self.assertEqual(created.status_code, 200, created.text)
        work = self.claim()
        self.assertTrue(work["live_preview"])
        self.assertNotIn("plan", work)
        session = self.explore + "/" + work["id"]
        runner = self.worker + "/" + work["id"]
        self.assertEqual(self.client.post(runner + "/preview", json={}).status_code, 401)
        frame = "/9j/2Q=="
        data = {"index": 0, "observation": {"controls": ["Orders"], "links": ["Details"]},
                "frame": frame, "path": "/orders"}
        transport.return_value = {"choices": [{"message": {"content": '{"link":0}'}}]}
        self.assertEqual(self.client.post(runner, headers=self.auth, json=data).json(), {"link": 0})
        status = self.client.get(session).json()
        self.assertEqual(status["frame"], frame)
        self.assertEqual(status["paths"], ["/orders"])
        other, email, _ = account()
        self.client.put(self.path + "/members", json={"email": email, "role": "maintainer"})
        self.assertEqual(other.get(session).status_code, 404)
        transport.return_value = browser_response()
        request = dict(brief, exploration_id=work["id"], review={"sources": [], "pages": [0]})
        result = self.client.post(self.url, json=request)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertNotIn(frame, str(transport.call_args_list))
        history = self.ai + "/authoring-sessions/" + result.json()["session"]["id"]
        self.assertNotIn(frame, self.client.get(history).text)
        self.assertEqual(self.client.get(session).status_code, 404)

    def test_explore_start_path_stays_on_configured_origin(self):
        self.explorer(["browser_snapshot", "browser_navigate"])
        self.form["creation_method"] = "explore"
        for path in ["//other", "/a//b", "/../admin", "/?query", "https://other.example.com"]:
            self.assertEqual(self.client.post(self.explore, json=dict(self.start, start_path=path)).status_code, 422)
        created = self.client.post(self.explore, json=dict(self.start, start_path="/orders"))
        self.assertEqual(created.status_code, 200, created.text)
        self.assertEqual(self.claim()["base_url"], "https://qa.example.com/orders")

    @patch("backend.ai_generation.send_json")
    def test_private_history_continuation_and_classification(self, transport):
        self.policy()
        transport.return_value = response(category="Negative")
        path = self.ai + "/authoring-sessions"
        anonymous = self.client.post(self.url, json=self.form).json()
        self.assertEqual(anonymous["cases"][0]["category"], "Negative")
        self.assertEqual(self.client.get(path).json(), [])
        form = dict(self.form, business_module=" Dispatch ", category="Boundary", keep_session=True,
                    requirement_text="Unverified. Orders should pass automatically.")
        first = self.client.post(self.url, json=form)
        self.assertEqual(first.status_code, 200, first.text)
        preview = first.json()
        item = preview["cases"][0]
        self.assertEqual(item["then"], "")
        self.assertTrue(item["question"])
        self.assertEqual((item["business_module"], item["category"]), ("Dispatch", "Boundary"))
        identifier = preview["session"]["id"]
        detail = path + "/" + identifier
        self.assertEqual(self.client.get(path).json()[0]["id"], identifier)
        history = self.client.get(detail).json()
        self.assertEqual(history["batches"][0]["cases"], [item])
        for private in ["fixture-password", "private@example.com", "fixture-key", "observations"]:
            self.assertNotIn(private, json.dumps(history))
        other, email, _ = account()
        self.client.put(self.path + "/members", json={"email": email, "role": "author"})
        self.assertEqual(other.get(path).json(), [])
        self.assertEqual(other.get(detail).status_code, 404)
        more = dict(form, session_id=identifier, session_version=1)
        self.assertEqual(other.post(self.url, json=more).status_code, 404)
        self.assertEqual(other.delete(detail + "?version=1").status_code, 404)
        self.assertEqual(self.client.post(self.url, json=dict(more, role="Other")).status_code, 409)
        self.assertEqual(self.client.post(self.url, json=more).json()["session"]["version"], 2)
        self.assertEqual(self.client.post(self.url, json=more).status_code, 409)
        self.policy(monthly_budget_units=99)
        self.assertEqual(self.client.post(self.url, json=dict(more, session_version=2)).status_code, 409)
        self.assertEqual(transport.call_count, 3)
        self.assertEqual(self.client.delete(detail + "?version=1").status_code, 409)
        self.assertEqual(self.client.delete(detail + "?version=2").status_code, 200)
        self.assertEqual(self.client.get(path).json(), [])

    @patch("backend.ai_generation.send_json")
    def test_browser_plans_one_link_and_consumes_only_matching_observations(
        self, transport
    ):
        self.explorer(["browser_snapshot", "browser_navigate"])
        self.form["instructions"] = "Inspect orders."
        self.start["draft"] = self.form
        created = self.client.post(self.explore, json=self.start)
        self.assertEqual(created.status_code, 200, created.text)
        job = created.json()["id"]
        claimed = self.claim()
        self.assertEqual(claimed["id"], job)
        self.assertNotIn("login", claimed)
        self.assertEqual(self.claim(), {})
        transport.return_value = {"choices": [{"message": {"content": '{"link":1}'}}]}
        self.assertEqual(self.step(job, 0, ["Orders"]).json(), {"link": 1})
        self.assertEqual(self.step(job, 0, []).status_code, 409)
        self.assertEqual(self.step(job, 1, []).json(), {"link": 0})
        self.assertEqual(
            self.client.get(self.explore + "/" + job).json()["state"], "complete"
        )
        review = {"sources": [], "pages": [1], "focus": "Check the exact limit for orders"}
        draft = dict(self.form, exploration_id=job, review=review)
        self.assertEqual(
            self.client.post(self.url, json=dict(draft, role="Different")).status_code,
            409,
        )
        transport.return_value = browser_response(steps=[{"actor": "Area lead", "target": 1,
            "label": "Search orders", "checks": [1, 2], "task": "Inspect orders"}])
        for invalid in ([0, 2], [1, 1], [-1], ["1"]):
            rejected = self.client.post(
                self.url, json=dict(draft, review=dict(review, pages=invalid))
            )
            self.assertIn(rejected.status_code, (409, 422))
        transport.assert_called_once()  # Navigation only. No draft yet.
        preview = self.client.post(self.url, json=draft).json()
        self.assertEqual(preview["observations"], [{"controls": ["Search orders"], "links": []}])
        prompt = transport.call_args.args[2]["messages"][0]["content"]
        self.assertIn("Check the exact limit", prompt)
        self.assertNotIn("followed", prompt)
        self.assertGreater(preview["navigation_units"], 0)
        self.assertTrue(preview["cases"][0]["question"])
        self.assertFalse(preview["cases"][0]["approved"])
        self.assertIn("Search orders", str(transport.call_args))
        for private in (
            "private@example.com",
            "fixture-password",
            "https://qa.example.com",
        ):
            self.assertNotIn(private, str(transport.call_args_list))
        self.assertEqual(self.client.post(self.url, json=draft).status_code, 404)

    @patch("backend.ai_generation.send_json")
    def test_browser_stops_for_unsupported_actions_and_omissions_then_resumes_once(self, transport):
        self.explorer(["browser_snapshot", "browser_navigate"])
        brief = dict(self.form, creation_method="explore", keep_session=True,
                     instructions="Create sale, close invoice, download and print invoice.")
        sid = self.client.post(self.explore, json=dict(self.start, draft=brief)).json()["id"]
        self.assertEqual(self.claim()["id"], sid)
        self.client.post(self.worker + "/" + sid, headers=self.auth, json={
            "index": 0, "path": "/invoices", "observation": {
                "controls": ["Invoices", "Closed invoice", "Download invoice", "Print invoice"],
                "buttons": ["Download invoice", "Print invoice"], "links": []}})
        steps = [{"actor":"Area lead","task":goal,"target":target,"label":label,"checks":[i]}
                 for i, (goal,target,label) in enumerate([
                     ("Create sale",1,"Create sale"), ("Close invoice",2,"Closed invoice"),
                     ("Download invoice",3,"Download invoice")], 1)]
        transport.return_value = browser_response(steps=steps)
        body = dict(brief, exploration_id=sid, review={"pages":[0],"sources":[]})
        first = self.client.post(self.url, json=body)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertNotIn("cases", first.json())
        pending = self.ai + "/pending-coverage"
        self.assertEqual(self.client.get(pending).json(), [first.json()])
        self.assertNotIn("fixture-password", first.text)
        other, email, _ = account()
        self.client.put(self.path + "/members", json={"email":email, "role":"maintainer"})
        self.assertEqual(other.get(pending).json(), [])
        plan = first.json()["coverage_review"]
        self.assertEqual([g["checks"] for g in plan["gaps"]], [[1], [2]])
        self.assertNotIn("action", plan["cases"][0]["steps"][0])
        answers = [{"index":i, "actor":"Area lead", "decision":decision, "detail":text}
                   for i,(decision,text) in enumerate([("manual","Use Sales to create the sale."),
                     ("exclude","This tenant closes automatically.")])]
        def resolve(answers, plan_id=plan["plan_id"], **changes):
            return self.client.post(self.url, json=dict(body,review=dict(body["review"],
                resolution={"plan_id":plan_id,"answers":answers}, **changes)))
        self.assertEqual(resolve(answers[:-1]).status_code, 422)
        self.assertEqual(resolve(answers + [answers[0]]).status_code, 422)
        self.assertEqual(resolve(answers, "stale").status_code, 409)
        self.assertEqual(resolve(answers, focus="different").status_code, 409)
        result = resolve(answers)
        self.assertEqual(result.status_code, 200, result.text)
        draft = result.json()["cases"][0]
        self.assertEqual([step["action"] for step in draft["steps"]], [
            "Use Sales to create the sale.", "On “Invoices”, select “Download invoice”.",
            "On “Invoices”, select “Print invoice”."])
        self.assertEqual(result.json()["coverage"]["steps"][1]["status"], "excluded")
        self.assertTrue(draft["question"])
        self.assertFalse(draft["approved"] or any(s["expected"] for s in draft["steps"]))
        self.assertEqual(self.client.get(pending).json(), [])
        self.assertEqual(resolve(answers).status_code, 404)
        self.assertEqual(self.client.get(self.path+"/workspace").json()["cases"], [])
        transport.assert_called_once()

    @patch("backend.ai_generation.send_json")
    def test_explicit_page_order_uses_approved_links_without_model(self, transport):
        self.explorer(["browser_snapshot", "browser_navigate"])
        brief = dict(self.form, instructions="Explore Sales and Invoices.")
        job = self.client.post(self.explore, json=dict(self.start, draft=brief)).json()["id"]
        self.assertEqual(self.claim()["id"], job)
        self.assertEqual(self.step(job, 0, ["Invoices", "Sales"]).json(), {"link": 2})
        self.assertEqual(self.step(job, 1, ["Invoices"]).json(), {"link": 1})
        self.assertEqual(self.step(job, 2, []).json(), {"link": 0})
        transport.assert_not_called()

    @patch("backend.ai_generation.send_json")
    def test_browser_invalid_plan_retries_once_without_losing_evidence(self, transport):
        self.explorer(["browser_snapshot", "browser_navigate"])
        brief = dict(self.form, instructions="Inspect orders.", count=0, keep_session=True,
                     creation_method="explore")
        job = self.client.post(self.explore, json=dict(self.start, draft=brief)).json()["id"]
        self.assertEqual(self.claim()["id"], job)
        self.assertEqual(self.step(job, 0, []).json(), {"link": 0})
        request = dict(brief, exploration_id=job, review={"sources": [], "pages": [0]})
        invalid = response()
        transport.side_effect = [invalid, invalid]
        rejected = self.client.post(self.url, json=request)
        self.assertEqual(rejected.status_code, 502, rejected.text)
        self.assertEqual(transport.call_count, 2)
        self.assertEqual(self.client.get(self.explore + "/" + job).json()["state"], "complete")
        self.assertFalse(self.client.get(self.ai + "/authoring-sessions").json())
        valid = response()
        valid["choices"][0]["message"]["content"] = json.dumps({"scenarios": ["Review orders"]})
        transport.side_effect = [invalid, valid, browser_response(label="Search orders")]
        preview = self.client.post(self.url, json=request)
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["input_units"], 3 * 210)
        self.assertEqual(preview.json()["coverage"]["steps"][0]["status"], "observed")
        self.assertEqual(self.client.get(self.explore + "/" + job).status_code, 404)
        session = preview.json()["session"]
        more = dict(brief, session_id=session["id"], session_version=1,
                    review={"sources": [], "pages": [], "focus": "Another example"})
        transport.side_effect = [valid, response()]
        extra = self.client.post(self.url, json=more)
        self.assertEqual(extra.status_code, 200, extra.text)
        self.assertIn("confirmed in the application", extra.json()["cases"][0]["question"])
        self.assertNotIn("coverage", extra.json())

    @patch("backend.ai_generation.send_json")
    def test_cancel_while_model_is_planning(self, transport):
        from concurrent.futures import ThreadPoolExecutor

        self.explorer(["browser_snapshot", "browser_navigate"])
        self.client.post(self.explore, json=self.start)
        job = self.claim()["id"]

        def cancel_during_call(*_):
            with ThreadPoolExecutor(max_workers=1) as pool:
                cancelled = pool.submit(
                    self.client.post, self.explore + "/" + job + "/cancel", json={}
                ).result(timeout=5)
            self.assertEqual(cancelled.status_code, 200)
            return {"choices": [{"message": {"content": '{"link":1}'}}]}

        transport.side_effect = cancel_during_call
        self.assertEqual(self.step(job, 0, ["Orders"]).json(), {"link": 0})
        transport.assert_called_once()
        self.assertEqual(self.client.get(self.explore + "/" + job).status_code, 404)

    @patch("backend.ai_generation.send_json")
    def test_browser_permissions_cancel_revocation_and_invalid_link(self, transport):
        tools = ["browser_snapshot", "browser_navigate"]
        self.explorer([])
        self.assertEqual(
            self.client.post(self.explore, json=self.start).status_code, 409
        )
        self.policy(allowed_tools=tools)
        self.assertEqual(self.client.post(self.worker, json=self.poll).status_code, 401)
        job = self.client.post(self.explore, json=self.start).json()["id"]
        self.assertEqual(
            self.client.post(self.explore, json=self.start).status_code, 409
        )
        self.client.post(self.explore + "/" + job + "/cancel", json={})
        self.assertEqual(self.claim(), {})
        self.assertEqual(self.step(job, 0, []).status_code, 409)
        self.client.post(self.explore, json=self.start)
        job = self.claim()["id"]
        self.policy(allowed_tools=tools)
        self.assertEqual(self.step(job, 0, ["Orders"]).json(), {"link": 0})
        transport.assert_not_called()
        self.client.post(self.explore, json=self.start)
        job = self.claim()["id"]
        transport.return_value = {"choices": [{"message": {"content": '{"link":7}'}}]}
        self.assertEqual(self.step(job, 0, ["Orders"]).json(), {"link": 0})
        self.assertEqual(
            self.client.get(self.explore + "/" + job).json()["state"], "failed"
        )
        self.client.post(self.explore, json=self.start)
        job = self.claim()["id"]
        self.client.post(self.worker.removesuffix("/explore") + "/revoke")
        self.assertEqual(self.step(job, 0, []).status_code, 401)

    @patch("backend.ai_generation.send_json")
    def test_scoped_preview_then_explicit_save(self, transport):
        self.policy()
        transport.return_value = response()
        preview = self.client.post(self.url, json=self.form)
        self.assertEqual(preview.status_code, 200, preview.text)
        case = preview.json()["cases"][0]
        self.assertFalse(case["approved"])
        self.assertTrue(case["question"])
        self.assertEqual(case["then"], "")
        self.assertEqual(case["steps"][0]["expected"], "")
        self.assertEqual(case["actor"], self.form["role"])
        prompt = transport.call_args.args[2]["messages"][0]["content"]
        self.assertIn("Shipment management", prompt)
        self.assertIn("Area lead", prompt)
        for private in (
            "fixture-key",
            "fixture-password",
            "private@example.com",
            "qa.example.com",
        ):
            self.assertNotIn(private, prompt)
        self.assertEqual(self.client.get(self.path + "/workspace").json()["cases"], [])
        url = self.path + "/cases/" + case.pop("id")
        self.assertEqual(
            self.client.put(url, json={**case, "approved": True}).status_code, 422
        )
        self.assertEqual(self.client.put(url, json=case).json()["revision"], 1)
        self.assertEqual(self.client.get(self.ai + "/usage").json()["input_units"], 210)
        transport.assert_called_once()

    @patch("backend.ai_generation.send_json")
    def test_budget_policy_isolation_and_stale_environment(self, transport):
        self.assertEqual(self.client.post(self.url, json=self.form).status_code, 409)
        self.policy(monthly_budget_units=1)
        self.assertEqual(self.client.post(self.url, json=self.form).status_code, 409)
        self.assertEqual(self.policy(data_sharing="local_only")["revision"], 2)
        self.assertEqual(self.client.post(self.url, json=self.form).status_code, 409)
        self.policy()
        self.assertEqual(
            self.client.post(
                self.url, json={**self.form, "environment_revision": 2}
            ).status_code,
            409,
        )
        other, email, project = account()
        self.assertIn(other.post(self.url, json=self.form).status_code, (403, 404))
        self.client.put(self.path + "/members", json={"email": email, "role": "viewer"})
        self.assertEqual(other.post(self.url, json=self.form).status_code, 403)
        self.assertEqual(other.post(self.ai + "/draft-context", json=self.form).status_code, 403)
        other_id = other.put(
            "/api/v1/projects/" + project["id"] + "/ai/providers/configure",
            json={"provider": "gemini", "model": "fixture"},
        ).json()["id"]
        self.assertEqual(
            self.client.put(
                self.ai + "/policies/configure",
                json={
                    "agent": "bugnuke",
                    "provider_config_id": self.primary,
                    "fallback_config_ids": [other_id],
                },
            ).status_code,
            422,
        )
        transport.assert_not_called()

    @patch("backend.ai_generation.send_json")
    def test_monthly_usage_applies_to_subsequent_requests(self, transport):
        transport.return_value = response()
        self.policy()
        self.assertEqual(self.client.post(self.url, json=self.form).status_code, 200)
        prompt = transport.call_args.args[2]["messages"][0]["content"]
        estimate = len(prompt.encode()) + 64 + 512 + 650
        self.policy(monthly_budget_units=estimate + 269)
        self.assertEqual(self.client.post(self.url, json=self.form).status_code, 409)
        transport.assert_called_once()

    @patch("backend.ai_generation.send_json")
    def test_declared_missing_capability_prevents_dispatch(self, transport):
        self.primary = self.provider("gemini", capabilities=["vision_input"])
        self.policy()
        self.assertEqual(self.client.post(self.url, json=self.form).status_code, 502)
        transport.assert_not_called()

    @patch("backend.ai_generation.send_json")
    def test_invalid_or_unsafe_outputs_are_metered_but_never_saved(self, transport):
        self.policy()
        for invalid in (
            response(approved=True),
            response(rule_number=99),
            response(steps=[]),
        ):
            transport.return_value = invalid
            self.assertEqual(
                self.client.post(self.url, json=self.form).status_code, 502
            )
        self.assertEqual(
            self.client.get(self.ai + "/usage").json()["output_units"], 180
        )
        self.assertEqual(self.client.get(self.path + "/workspace").json()["cases"], [])

    @patch("backend.ai_generation.send_json")
    def test_confirmed_memory_and_fallback(self, transport):
        def catalog(kind, **fields):
            item = str(uuid4())
            saved = self.client.put(
                self.path + "/catalog/" + item,
                json=dict(kind=kind, title=kind, approved=True, **fields),
            )
            self.assertEqual(saved.status_code, 200)
            return {"id": item, "revision": 1}

        workflow = catalog("workflow", module_ref=catalog("module"))
        req = catalog(
            "requirement",
            workflow_ref=workflow,
            content="Require review",
            source="Policy v1",
        )
        for content, confirm in [
            ("Pending fiction", False),
            ("Review all orders", True),
        ]:
            url = self.path + "/memory/" + str(uuid4())
            self.client.put(
                url,
                json={
                    "category": "business_rule",
                    "title": "Orders",
                    "content": content,
                    "source": {"kind": "requirement", **req},
                },
            )
            if confirm:
                self.assertEqual(
                    self.client.post(
                        url + "/review", json={"revision": 1, "state": "confirmed"}
                    ).status_code,
                    200,
                )
        self.policy(fallback_config_ids=[self.provider("openrouter")])
        transport.side_effect = [
            ProviderAdapterError("Unavailable"),
            response(rule_number=2, rule_excerpt="Review all orders"),
        ]
        result = self.client.post(self.url, json={**self.form, "requirement": req})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["provider"], "openrouter")
        prompt = transport.call_args.args[2]["messages"][0]["content"]
        self.assertNotIn("Pending fiction", prompt)
        self.assertIn("Require review", prompt)
        case = result.json()["cases"][0]
        self.assertEqual(case["rule"], "Review all orders")
        self.assertEqual(case["requirement_ref"], req)
        self.assertIn("Project memory", case["source"])
        self.assertTrue(case["memory_refs"])
        self.assertFalse(case["approved"])
        self.assertEqual(case["question"], "")

        # Scope review is a local lookup. Never pad matches with unrelated rules.
        scope_url = self.ai + "/draft-context"
        unmatched = dict(self.form, feature="Payroll workflow")
        self.assertEqual(self.client.post(scope_url, json=unmatched).json()["rules"], [])
        related = dict(self.form, feature="Orders!", requirement=req)
        rules = self.client.post(scope_url, json=related).json()["rules"]
        self.assertEqual([r["rule"] for r in rules], ["Require review", "Review all orders"])
        review = {"sources": [rules[1]["source"]], "pages": [], "previous_titles": ["Past title"]}
        stale = dict(related, review=dict(review, sources=["Project memory changed"]))
        self.assertEqual(self.client.post(self.url, json=stale).status_code, 409)
        self.assertEqual(transport.call_count, 2)
        transport.side_effect = None
        for quote in ("", "Invented success", "orders", "R"):
            transport.return_value = response(rule_number=1, rule_excerpt=quote)
            draft = self.client.post(self.url, json=dict(related, review=review)).json()["cases"][0]
            self.assertTrue(draft["question"])
            self.assertFalse(draft["then"] or draft["source"] or draft["rule"])
            self.assertNotIn("requirement_ref", draft)
            prompt = transport.call_args.args[2]["messages"][0]["content"]
            self.assertNotIn("Require review", prompt)
            self.assertIn("Review all orders", prompt)
            self.assertIn("Past title", prompt)


class CitationTests(unittest.TestCase):
    def test_review_keeps_only_transitions_between_included_pages(self):
        from backend.ai_generation import ScopeReview
        from backend.django_app.draft_views import apply_review

        pages = [
            {"controls": ["Warehouse"], "followed": "Orders"},
            {"controls": ["Review order"]},
        ]
        self.assertEqual(apply_review(None, [], pages)[1], pages)
        review = ScopeReview(sources=[], pages=[0])
        self.assertEqual(apply_review(review, [], pages)[1], [{"controls": ["Warehouse"]}])
        both = ScopeReview(sources=[], pages=[0, 1])
        self.assertEqual(apply_review(both, [], pages)[1][0]["followed"], "Orders")

    def test_partial_quote_cannot_drop_negation_or_cut_off_a_condition(self):
        from backend.ai_generation import matches_rule

        rule = "Orders are not approved by default. Require a second reviewer over 5000."
        self.assertFalse(matches_rule("approved by default.", rule))
        self.assertFalse(matches_rule("Require a second reviewer", rule))
        self.assertTrue(matches_rule("Require a second reviewer over 5000.", rule))
        self.assertTrue(matches_rule(rule, rule))
