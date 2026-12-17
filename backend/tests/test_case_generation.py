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

    @patch("backend.ai_generation.send_json")
    def test_browser_plans_one_link_and_consumes_only_matching_observations(
        self, transport
    ):
        self.explorer(["browser_snapshot", "browser_navigate"])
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
        draft = dict(self.form, exploration_id=job)
        self.assertEqual(
            self.client.post(self.url, json=dict(draft, role="Different")).status_code,
            409,
        )
        transport.return_value = response()
        preview = self.client.post(self.url, json=draft).json()
        self.assertEqual(len(preview["observations"]), 2)
        self.assertEqual(preview["observations"][0]["followed"], "Orders")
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
            response(rule_number=2),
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
        self.assertFalse(case["approved"])
        self.assertEqual(case["question"], "")
