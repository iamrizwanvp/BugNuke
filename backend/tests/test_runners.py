import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from starlette.testclient import TestClient
from backend.django_app.asgi import application as app
from support import account
from runner.__main__ import origin, save_config, load_config


class RunnerClientTests(unittest.TestCase):
    def test_private_identity_and_secure_transport(self):
        for url in (
            "http://remote.invalid",
            "https://u:p@host.invalid",
            "https://host.invalid/path",
            "https://host.invalid?token=x",
        ):
            with self.assertRaises(ValueError):
                origin(url)
        self.assertEqual(origin("http://127.0.0.1:8000/"), "http://127.0.0.1:8000")
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "identity"
            data = {
                "server": "https://bugnuke.example.invalid",
                "project": str(uuid4()),
                "runner_id": str(uuid4()),
                "credential": "fixture-only",
            }
            save_config(folder, data)
            self.assertEqual(load_config(folder), data)
            with self.assertRaises(FileExistsError):
                save_config(folder, data)
            (folder / "identity.json").chmod(0o644)
            with self.assertRaises(ValueError):
                load_config(folder)


@unittest.skipUnless(
    os.environ.get("BUGNUKE_TEST_DB") == "1", "requires a disposable migrated database"
)
class RunnerEnrollmentTests(unittest.TestCase):
    def test_single_use_pairing_protocol_revocation_and_scope(self):
        owner, _, project = account()
        path = "/api/v1/projects/" + project["id"] + "/runners"
        agent = TestClient(app, base_url="http://localhost")
        other, email, _ = account()
        # Viewer can inspect metadata but cannot enroll or revoke.
        self.assertEqual(
            owner.put(
                "/api/v1/projects/" + project["id"] + "/members",
                json={"email": email, "role": "viewer"},
            ).status_code,
            200,
        )
        self.assertEqual(other.post(path + "/pairing-tokens", json={}).status_code, 403)
        code = owner.post(path + "/pairing-tokens", json={}).json()
        body = {
            "token": code["token"],
            "instance_id": str(uuid4()),
            "name": "Fixture runner",
            "protocol": 1,
            "platform": "linux",
        }
        self.assertEqual(
            agent.post(path + "/pair", json={**body, "protocol": 2}).status_code, 422
        )
        wrong_path = "/api/v1/projects/" + str(uuid4()) + "/runners"
        self.assertEqual(agent.post(wrong_path + "/pair", json=body).status_code, 401)
        paired = agent.post(path + "/pair", json=body)
        self.assertEqual(paired.status_code, 200, paired.text)
        identity = paired.json()
        self.assertEqual(agent.post(path + "/pair", json=body).status_code, 401)
        code2 = owner.post(path + "/pairing-tokens", json={}).json()
        self.assertEqual(
            agent.post(
                path + "/pair", json={**body, "token": code2["token"]}
            ).status_code,
            409,
        )
        hello_path = path + "/" + identity["runner_id"] + "/hello"
        hello = {"protocol": 1, "platform": "linux", "capabilities": ["fixture_noop"]}
        self.assertEqual(agent.post(hello_path, json=hello).status_code, 401)
        headers = {"authorization": "Bearer " + identity["credential"]}
        self.assertEqual(
            agent.post(hello_path, json=hello, headers=headers).status_code, 200
        )
        # Simulate reconnecting with persisted identity, without consuming another code.
        agent = TestClient(app, base_url="http://localhost")
        self.assertEqual(
            agent.post(hello_path, json=hello, headers=headers).status_code, 200
        )
        self.assertEqual(
            agent.post(
                hello_path,
                json={**hello, "capabilities": ["web_playwright"]},
                headers=headers,
            ).status_code,
            422,
        )
        listing = owner.get(path).json()
        self.assertEqual(len(listing), 1)
        self.assertIsNotNone(listing[0]["last_seen"])
        rendered = json.dumps(listing) + json.dumps(
            owner.get("/api/v1/projects/" + project["id"] + "/audit").json()
        )
        for secret in (
            identity["credential"],
            code["token"],
            "credential_hash",
            "token_hash",
        ):
            self.assertNotIn(secret, rendered)
        self.assertEqual(
            other.post(
                path + "/" + identity["runner_id"] + "/revoke", json={}
            ).status_code,
            403,
        )
        self.assertEqual(
            owner.post(
                path + "/" + identity["runner_id"] + "/revoke", json={}
            ).status_code,
            200,
        )
        self.assertEqual(
            agent.post(hello_path, json=hello, headers=headers).status_code, 401
        )
        revoked_at = owner.get(path).json()[0]["revoked_at"]
        self.assertIsNotNone(revoked_at)
        self.assertEqual(
            owner.post(path + "/" + identity["runner_id"] + "/revoke", json={}).status_code,
            200,
        )
        self.assertEqual(owner.get(path).json()[0]["revoked_at"], revoked_at)
        self.assertEqual(
            owner.post(path + "/pairing-tokens/revoke", json={}).status_code, 200
        )
        self.assertEqual(
            agent.post(
                path + "/pair",
                json={**body, "instance_id": str(uuid4()), "token": code2["token"]},
            ).status_code,
            401,
        )
        expired = owner.post(path + "/pairing-tokens", json={}).json()
        with patch(
            "backend.runners.now",
            return_value=datetime.now(timezone.utc) + timedelta(minutes=6),
        ):
            self.assertEqual(
                agent.post(
                    path + "/pair", json={**body, "token": expired["token"]}
                ).status_code,
                401,
            )
