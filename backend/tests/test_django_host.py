import unittest
from pathlib import Path
from starlette.testclient import TestClient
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


    @unittest.skipUnless(
        (Path(__file__).resolve().parents[2] / "frontend/out/icon.svg").is_file(),
        "requires the frontend export",
    )
    def test_dashboard_and_exported_asset(self):
        client = TestClient(application, base_url="http://localhost")
        page = client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn('name="bugnuke-api"', page.text)
        with client.stream("GET", "/icon.svg") as icon:
            self.assertEqual(icon.status_code, 200)
            self.assertIn("image/svg+xml", icon.headers["content-type"])
            self.assertIn(b"<svg", icon.read())
