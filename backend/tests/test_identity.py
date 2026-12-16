import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4
from django.db import IntegrityError
from sqlalchemy import text
from starlette.testclient import TestClient
from backend.django_app.asgi import application as app
from backend.django_app.models import AuditEvent
from backend.db import engine
from backend.identity import COOKIE, digest, set_scope
from support import PASSWORD, account


@unittest.skipUnless(
    os.environ.get("BUGNUKE_TEST_DB") == "1", "requires a disposable migrated database"
)
class IdentityTests(unittest.TestCase):
    def test_profile_keeps_account_password_private_across_revisions(self):
        owner, _, project = account()
        url = "/api/v1/projects/" + project["id"] + "/environments"
        entry = dict(id=str(uuid4()), role="Dispatch lead", email="dispatch@example.com")
        profile = dict(project_type="Warehouse portal", description="Review orders",
                       login_url="https://qa.example.com/login", accounts=[entry])
        data = dict(name="QA", base_url="https://qa.example.com", profile=profile)
        self.assertEqual(owner.put(url, json=data).status_code, 422)
        entry["password"] = str(uuid4())
        created = owner.put(url, json=data)
        self.assertEqual(created.status_code, 200)
        secret = entry.pop("password")
        self.assertNotIn(secret, created.text)
        self.assertEqual(created.json()["profile"]["accounts"],
                         [{**entry, "credential_configured": True}])
        data["revision"] = 1
        profile["description"] = "Review all orders"
        updated = owner.put(url, json=data)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["revision"], 2)
        self.assertEqual(owner.get(url).json(), [updated.json()])
        self.assertTrue(updated.json()["profile"]["accounts"][0]["credential_configured"])
        data["revision"] = 2
        entry["email"] = "other@example.com"
        self.assertEqual(owner.put(url, json=data).status_code, 422)
        self.assertEqual(owner.get(url).json(), [updated.json()])

    def test_authentication_limit_persists_and_resets_after_window(self):
        client, email, _ = account()
        key = digest("email:" + email)
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE auth_attempt SET attempts=40 WHERE key=:key"), {"key": key}
            )
        data = {"email": email, "password": PASSWORD}
        self.assertEqual(client.post("/api/v1/auth/login", json=data).status_code, 429)
        with engine.begin() as conn:
            attempts = conn.execute(
                text("SELECT attempts FROM auth_attempt WHERE key=:key"), {"key": key}
            ).scalar_one()
            self.assertEqual(attempts, 41)
            conn.execute(
                text("UPDATE auth_attempt SET window_start=now()-interval '16 minutes' WHERE key=:key"),
                {"key": key},
            )
        self.assertEqual(client.post("/api/v1/auth/login", json=data).status_code, 200)

    def test_login_replaces_existing_session_only_with_valid_credentials(self):
        client, email, _ = account()
        original = client.cookies.get(COOKIE)
        rejected = client.post(
            "/api/v1/auth/login", json={"email": email, "password": "incorrect-passphrase"}
        )
        self.assertEqual(rejected.status_code, 401)
        self.assertEqual(client.get("/api/v1/auth/session").status_code, 200)
        accepted = client.post(
            "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertNotEqual(client.cookies.get(COOKIE), original)
        self.assertEqual(
            client.get("/api/v1/auth/session").json()["csrf"], accepted.json()["csrf"]
        )
        expired = TestClient(app, base_url="http://localhost")
        expired.cookies.set(COOKIE, original)
        self.assertEqual(expired.get("/api/v1/auth/session").status_code, 401)

    def test_concurrent_environment_edits_create_one_revision_and_audit_event(self):
        owner, _, project = account()
        prefix = "/api/v1/projects/" + project["id"]
        barrier = Barrier(2)

        def edit(label):
            client = TestClient(app, base_url="http://localhost")
            client.cookies.set(COOKIE, owner.cookies.get(COOKIE))
            client.headers["x-csrf-token"] = owner.headers["x-csrf-token"]
            barrier.wait(timeout=5)
            return client.put(
                prefix + "/environments",
                json={"name": "Sandbox", "base_url": f"https://{label}.example.invalid"},
            )

        with ThreadPoolExecutor(2) as pool:
            accepted, stale = sorted(
                pool.map(edit, ("first", "second")),
                key=lambda response: response.status_code,
            )
        self.assertEqual((accepted.status_code, stale.status_code), (200, 409))
        self.assertEqual(
            stale.json(), {"detail": "Environment changed. Reload its latest settings."}
        )
        self.assertEqual(accepted.json()["revision"], 1)
        self.assertEqual(owner.get(prefix + "/environments").json(), [accepted.json()])
        self.assertEqual(
            sum(
                record["action"] == "environment.updated"
                for record in owner.get(prefix + "/audit").json()
            ),
            1,
        )

    def test_environment_edit_rolls_back_if_audit_insert_fails(self):
        owner, _, project = account()
        url = "/api/v1/projects/" + project["id"] + "/environments"
        data = {"name": "Sandbox", "base_url": "https://erp.example.invalid"}
        with patch.object(AuditEvent.objects, "create", side_effect=IntegrityError):
            failed = owner.put(url, json=data)
        self.assertEqual(failed.status_code, 500)
        self.assertEqual(owner.get(url).json(), [])
        retried = owner.put(url, json=data)
        self.assertEqual(retried.status_code, 200)
        self.assertEqual(retried.json()["revision"], 1)

    def test_expired_session_cannot_read_or_rotate(self):
        client, _, _ = account()
        self.assertEqual(client.get("/api/v1/auth/session").status_code, 200)
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE app_session SET expires_at=now() WHERE token_hash=:token"),
                {"token": digest(client.cookies.get(COOKIE))},
            )
        for response in (
            client.get("/api/v1/auth/session"),
            client.post("/api/v1/auth/rotate"),
        ):
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json(), {"detail": "Sign in to BugNuke."})

    def test_concurrent_session_rotation_issues_one_replacement(self):
        original, _, _ = account()
        barrier = Barrier(2)

        def rotate(_):
            client = TestClient(app, base_url="http://localhost")
            client.cookies.set(COOKIE, original.cookies.get(COOKIE), domain="localhost.local")
            client.headers["x-csrf-token"] = original.headers["x-csrf-token"]
            barrier.wait(timeout=5)
            response = client.post("/api/v1/auth/rotate")
            return response, client

        with ThreadPoolExecutor(2) as pool:
            accepted, rejected = sorted(
                pool.map(rotate, range(2)), key=lambda attempt: attempt[0].status_code
            )
        self.assertEqual((accepted[0].status_code, rejected[0].status_code), (200, 401))
        self.assertEqual(original.get("/api/v1/auth/session").status_code, 401)
        replacement = accepted[1].get("/api/v1/auth/session")
        self.assertEqual(replacement.status_code, 200)
        self.assertEqual(replacement.json()["csrf"], accepted[0].json()["csrf"])

    def test_projects_roles_sessions_and_database_scope(self):
        owner, email, first = account()
        other, other_email, foreign = account()
        project = owner.post(
            "/api/v1/organizations/" + first["organization_id"] + "/projects",
            json={"name": "Second project"},
        ).json()
        prefix = "/api/v1/projects/" + first["id"]
        second = "/api/v1/projects/" + project["id"]
        alien = "/api/v1/projects/" + foreign["id"]
        self.assertEqual(owner.get(alien + "/workspace").status_code, 404)
        self.assertEqual(other.get(prefix + "/workspace").status_code, 404)
        self.assertEqual(
            owner.get(second + "/workspace").json(), {"cases": [], "runs": []}
        )
        case_id = str(uuid4())
        case = dict(
            title="Scoped",
            engine="API",
            actor="Buyer",
            given="Draft",
            when="Submit",
            then="Pending",
            rule="Review",
            source="Policy v1",
            question="",
            approved=True,
        )
        self.assertEqual(
            owner.put(prefix + "/cases/" + case_id, json=case).status_code, 200
        )
        self.assertEqual(owner.get(second + "/workspace").json()["cases"], [])
        self.assertEqual(
            other.put(prefix + "/cases/" + case_id, json=case).status_code, 404
        )
        member_url = prefix + "/members"
        self.assertEqual(
            owner.put(
                member_url, json={"email": other_email, "role": "viewer"}
            ).status_code,
            200,
        )
        self.assertEqual(other.get(prefix + "/workspace").status_code, 200)
        self.assertEqual(other.get(prefix + "/audit").status_code, 403)
        denied = other.get(second + "/workspace")
        self.assertEqual(denied.status_code, 404)
        self.assertEqual(denied.json(), {"detail": "Project unavailable."})
        self.assertEqual(
            other.put(prefix + "/cases/" + str(uuid4()), json=case).status_code, 403
        )
        owner.put(member_url, json={"email": other_email, "role": "author"})
        self.assertEqual(
            other.put(prefix + "/cases/" + str(uuid4()), json=case).status_code, 403
        )
        draft_id = str(uuid4())
        self.assertEqual(
            other.put(
                prefix + "/cases/" + draft_id, json={**case, "approved": False}
            ).status_code,
            200,
        )
        owner.put(member_url, json={"email": other_email, "role": "reviewer"})
        rejected_project = other.post(
            "/api/v1/organizations/" + first["organization_id"] + "/projects",
            json={"name": "Unauthorized project"},
        )
        self.assertEqual(rejected_project.status_code, 404)
        self.assertEqual(rejected_project.json(), {"detail": "Organization unavailable."})
        audit = other.get(prefix + "/audit")
        self.assertEqual(audit.status_code, 200)
        self.assertEqual(audit.json()[0]["action"], "membership.changed")
        self.assertEqual(other.get(second + "/audit").status_code, 404)
        self.assertEqual(
            [entry["action"] for entry in owner.get(second + "/audit").json()],
            ["project.created"],
        )
        self.assertEqual(
            other.put(
                prefix + "/cases/" + draft_id, json={**case, "revision": 1}
            ).status_code,
            200,
        )
        no_csrf = TestClient(app, base_url="http://localhost")
        no_csrf.cookies.set(COOKIE, owner.cookies.get(COOKIE))
        self.assertEqual(
            no_csrf.put(
                member_url, json={"email": other_email, "role": "viewer"}
            ).status_code,
            403,
        )
        self.assertEqual(
            owner.put(
                member_url,
                json={"email": other_email, "role": "viewer"},
                headers={"Origin": "https://other.invalid"},
            ).status_code,
            403,
        )
        before = owner.cookies.get(COOKIE)
        rotated = owner.post("/api/v1/auth/rotate")
        self.assertEqual(rotated.status_code, 200)
        owner.headers["x-csrf-token"] = rotated.json()["csrf"]
        self.assertNotEqual(before, owner.cookies.get(COOKIE))
        self.assertEqual(no_csrf.get("/api/v1/auth/session").status_code, 401)
        owner.post("/api/v1/auth/logout")
        self.assertEqual(owner.get(prefix + "/workspace").status_code, 401)
        # Even an unscoped SQL query runs as an unprivileged role and returns no rows.
        with engine.begin() as conn:
            self.assertEqual(
                conn.execute(text("SELECT current_user")).scalar_one(),
                "bugnuke_runtime",
            )
            self.assertEqual(
                conn.execute(text("SELECT count(*) FROM case_revision")).scalar_one(), 0
            )
            set_scope(conn, first["id"])
            self.assertEqual(
                conn.execute(text("SELECT count(*) FROM case_revision")).scalar_one(), 3
            )
        with engine.begin() as conn:
            self.assertEqual(
                conn.execute(text("SELECT count(*) FROM case_revision")).scalar_one(), 0
            )
        with engine.begin() as conn:
            hashes = conn.execute(
                text("SELECT password_hash FROM app_user WHERE email=:email"),
                {"email": email},
            ).scalar_one()
        self.assertNotIn("fixture-passphrase", hashes)

    def test_encrypted_environment_and_session_cookie(self):
        client, _, project = account()
        prefix = "/api/v1/projects/" + project["id"]
        secret = "synthetic-credential-never-return"
        configured = client.put(
            prefix + "/environments",
            json={
                "name": "Staging",
                "base_url": "https://erp.example.invalid",
                "credential": secret,
            },
        )
        self.assertEqual(configured.status_code, 200)
        self.assertNotIn(secret, configured.text)
        self.assertTrue(configured.json()["credential_configured"])
        self.assertNotIn(secret, client.get(prefix + "/environments").text)
        self.assertNotIn(secret, client.get(prefix + "/audit").text)
        with engine.begin() as conn:
            set_scope(conn, project["id"])
            encrypted = conn.execute(
                text("SELECT secret FROM project_environment")
            ).scalar_one()
        self.assertNotIn(secret.encode(), encrypted)
        from backend.secrets import cipher

        self.assertEqual(cipher().decrypt(encrypted).decode(), secret)
        self.assertEqual(
            client.put(
                prefix + "/environments",
                json={
                    "name": "Staging",
                    "base_url": "https://erp.example.invalid",
                    "revision": 1,
                },
            ).status_code,
            200,
        )
        settings = client.get(prefix + "/environments")
        self.assertEqual(settings.status_code, 200)
        self.assertEqual(
            settings.json(),
            [{
                "name": "Staging",
                "revision": 2,
                "base_url": "https://erp.example.invalid",
                "credential_configured": True,
            }],
        )
        unsafe = client.put(
            prefix + "/environments",
            json={
                "name": "Staging",
                "base_url": "https://name:" + secret + "@erp.invalid",
            },
        )
        self.assertEqual(unsafe.status_code, 422)
        self.assertNotIn(secret, unsafe.text)
        cleared = client.put(
            prefix + "/environments",
            json={
                "name": "Staging",
                "base_url": "https://erp.example.invalid",
                "revision": 2,
                "credential": "",
            },
        )
        self.assertEqual(cleared.status_code, 200)
        self.assertFalse(cleared.json()["credential_configured"])
        self.assertEqual(client.get(prefix + "/environments").json(), [cleared.json()])
        cookie = client.post("/api/v1/auth/rotate").headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=strict", cookie)
        self.assertNotIn(secret, cookie)
