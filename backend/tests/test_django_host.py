import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.django_app.asgi import application


class DjangoHostTests(unittest.TestCase):
    def test_health_and_compatibility_boundary(self):
        client = TestClient(application, base_url="http://localhost")
        live = client.get("/api/v1/health/live")
        self.assertEqual(live.status_code, 200)
        self.assertEqual(live.json(), {"status": "alive"})
        self.assertIn("nosniff", live.headers["x-content-type-options"])
        self.assertEqual(client.post("/api/v1/health/live").status_code, 405)
        self.assertEqual(client.get("/api/v1/auth/session").status_code, 401)
        self.assertEqual(
            client.get(
                "/api/v1/health/live", headers={"host": "untrusted.invalid"}
            ).status_code,
            400,
        )
