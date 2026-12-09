import unittest
from unittest.mock import patch

from starlette.testclient import TestClient
from sqlalchemy.exc import OperationalError

from backend.django_app.asgi import application as app


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app, base_url="http://localhost")

    def test_process_remains_live_when_database_fails(self):
        error = OperationalError("connect", {}, Exception("fixture-password"))
        with patch("backend.health.engine.connect", side_effect=error):
            self.assertEqual(self.client.get("/api/v1/health/live").json(), {"status": "alive"})
            response = self.client.get("/api/v1/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["checks"]["database"], "unavailable")
        self.assertNotIn("fixture-password", response.text)

    def test_schema_must_match_the_application(self):
        with patch("backend.health.MigrationContext.configure") as context:
            context.return_value.get_current_revision.return_value = None
            with patch("backend.health.engine.connect"):
                response = self.client.get("/api/v1/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["checks"]["database"], "migration_required")

    def test_unbuilt_frontend_is_unready(self):
        with patch("backend.health.MigrationContext.configure") as context:
            from backend.health import required_revision
            context.return_value.get_current_revision.return_value = required_revision
            with patch("backend.health.engine.connect"), patch("backend.health.Path.is_file", return_value=False):
                response = self.client.get("/api/v1/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["checks"]["frontend"], "build_required")
