import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from backend.model_catalog import list_models
from backend.provider_adapters import ProviderAdapterError


class CatalogTests(unittest.TestCase):
    def catalog(self, provider, pages, key="fixture", endpoint=None):
        self.calls = []

        def get(request, timeout):
            self.calls.append(request)
            self.assertLessEqual(timeout, 10)
            self.assertNotIn("fixture", request.full_url)
            return io.BytesIO(json.dumps(pages.pop(0)).encode())

        return list_models(provider, endpoint, key, get)

    def test_gemini_pages_and_generation_filter(self):
        row = {"name": "models/flash", "supportedGenerationMethods": ["generateContent"]}
        models = self.catalog("gemini", [
            {"models": [row, {"name": "models/embedding", "supportedGenerationMethods": ["embedContent"]}],
             "nextPageToken": "abc&123"},
            {"models": [row, dict(row, name="models/alpha")]},
        ])
        self.assertEqual(models, ["alpha", "flash"])
        self.assertIn("pageToken=abc%26123", self.calls[1].full_url)
        self.assertEqual(self.calls[0].get_header("X-goog-api-key"), "fixture")

    def test_anthropic_lists_without_generation(self):
        self.assertEqual(self.catalog("anthropic", [
            {"data": [{"id": "claude-b"}], "has_more": True, "last_id": "claude-b"},
            {"data": [{"id": "claude-a"}]},
        ]), ["claude-a", "claude-b"])
        self.assertIn("/v1/models?", self.calls[0].full_url)
        self.assertEqual(self.calls[0].get_method(), "GET")
        self.assertIn("after_id=claude-b", self.calls[1].full_url)
        self.assertEqual(self.calls[1].get_header("X-api-key"), "fixture")

    @patch.dict(os.environ, BUGNUKE_AI_ENDPOINTS="https://example.test/api")
    def test_compatible_and_local(self):
        for provider in ("openai", "openrouter", "xai", "custom"):
            endpoint = "https://example.test/api" if provider == "custom" else None
            names = self.catalog(provider, [{"data": [{"id": "qa/test"}]}], endpoint=endpoint)
            self.assertEqual(names, ["qa/test"])
            self.assertTrue(self.calls[0].full_url.endswith("/models"))
            self.assertEqual(self.calls[0].get_header("Authorization"), "Bearer fixture")
        names = self.catalog("ollama", [{"models": [{"name": "local:8b"}]}], key="")
        self.assertEqual(names, ["local:8b"])
        self.assertEqual(self.calls[0].full_url, "http://127.0.0.1:11434/api/tags")

    def test_reject_unapproved_and_hide_errors(self):
        with self.assertRaises(ProviderAdapterError):
            self.catalog("openai", [], endpoint="https://unapproved.invalid")
        self.assertFalse(self.calls)

        def denied(*args, **kwargs):
            raise HTTPError("https://example.test", 401, "fixture", {}, None)

        with self.assertRaises(ProviderAdapterError) as error:
            list_models("openai", None, "fixture", denied)
        self.assertNotIn("fixture", str(error.exception))
        with self.assertRaises(ProviderAdapterError):
            self.catalog("openai", [{"data": "invalid"}])


@unittest.skipUnless(os.getenv("BUGNUKE_TEST_DB") == "1", "requires disposable database")
class SavedCredentialTests(unittest.TestCase):
    @patch("backend.django_app.ai_views.list_models", return_value=["gpt-example"])
    def test_key_scope_and_reuse(self, lookup):
        from support import account

        client, _, project = account()
        other, _, other_project = account()
        path = "/api/v1/projects/" + project["id"] + "/ai"
        save = path + "/providers/configure"
        saved = client.put(save, json={"provider": "openai", "model": "old", "credential": "fixture-key"}).json()
        query = {"provider": "openai", "credential_id": saved["id"], "credential_revision": 1}
        for change in [{"provider": "gemini"}, {"endpoint": "https://elsewhere.test"},
                       {"credential_revision": 2}, {"credential": "another"}]:
            self.assertEqual(client.post(path + "/models", json=query | change).status_code, 409)
            self.assertEqual(client.put(save, json=query | change | {"model": "new"}).status_code, 409)
        self.assertEqual(other.post("/api/v1/projects/" + other_project["id"] + "/ai/models", json=query).status_code, 409)
        lookup.assert_not_called()
        self.assertEqual(client.post(path + "/models", json=query).json(), {"models": ["gpt-example"]})
        lookup.assert_called_once_with("openai", None, "fixture-key")
        new = client.put(save, json=query | {"model": "gpt-example"}).json()
        self.assertTrue(new["credential_configured"])
        self.assertNotEqual(new["id"], saved["id"])
        self.assertNotIn("fixture-key", client.get(path + "/providers").text)
        test = client.post(path + "/providers/" + new["id"] + "/test", json={})
        self.assertTrue(test.json()["model_found"])
        self.assertEqual(lookup.call_count, 2)
