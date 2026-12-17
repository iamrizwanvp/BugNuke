from uuid import uuid4
from starlette.testclient import TestClient
from backend.django_app.asgi import application as app

PASSWORD = "fixture-passphrase-long-enough"


def account():
    # Each fixture is a different workstation. Preserve one peer within a test
    # without exhausting the shared sign-in limit across independent tests.
    client = TestClient(app, base_url="http://localhost", client=(str(uuid4()), 50000))
    email = str(uuid4()) + "@example.invalid"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "name": "Fixture",
            "organization": "Organization " + email[:8],
        },
    )
    assert response.status_code == 200, response.text
    client.headers["x-csrf-token"] = response.json()["csrf"]
    session = client.get("/api/v1/auth/session").json()
    project = session["projects"][0]
    return client, email, project
