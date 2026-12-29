"""Every route needs a proven identity, and only a token Microsoft signed for this app is proof."""
import re
import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.core import auth
from app.core.config import settings
from app.main import app

TENANT, CLIENT = "tenant-1", "client-1"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC = {"/", "/api/v1/health", "/api/v1/webhooks/github"}
ROUTES = sorted(
    (method.upper(), path)
    for path, methods in app.openapi()["paths"].items() if path not in PUBLIC
    for method in methods
)


@pytest.fixture
def client(monkeypatch):
    """The app as it runs on a server: Entra is set up and unsigned names are refused."""
    class Keys:
        def get_signing_key_from_jwt(self, _token):
            return type("Found", (), {"key": KEY.public_key()})

    monkeypatch.setattr(settings, "ALLOW_UNVERIFIED_REVIEWER", False)
    monkeypatch.setattr(settings, "ENTRA_TENANT_ID", TENANT)
    monkeypatch.setattr(settings, "ENTRA_CLIENT_ID", CLIENT)
    monkeypatch.setattr(auth, "_entra_keys", lambda _tenant: Keys())
    return TestClient(app)


def token(key=KEY, algorithm="RS256", **changes):
    claims = {
        "sub": "s", "oid": "o", "preferred_username": "dev@example.com", "aud": CLIENT,
        "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0", "exp": int(time.time()) + 60,
    } | changes
    return jwt.encode(claims, key, algorithm=algorithm)


def me(client, value):
    return client.get("/api/v1/me", headers={"Authorization": f"Bearer {value}"})


def test_a_real_token_signs_in(client):
    response = me(client, token())
    assert response.status_code == 200
    assert response.json()["username"] == "dev@example.com"


@pytest.mark.parametrize("name,value", [
    ("made up", "anything"),
    ("empty", ""),
    ("other key", token(rsa.generate_private_key(public_exponent=65537, key_size=2048))),
    ("shared secret", token("x" * 32, "HS256")),
    ("expired", token(exp=int(time.time()) - 60)),
    ("meant for another app", token(aud="00000003-0000-0000-c000-000000000000")),
    ("from another tenant", token(iss="https://login.microsoftonline.com/other/v2.0")),
])
def test_other_tokens_are_refused(client, name, value):
    assert me(client, value).status_code == 401, name


def test_a_bare_reviewer_name_is_not_proof(client):
    assert client.get("/api/v1/me", headers={"X-Reviewer-Login": "admin"}).status_code == 401


def test_unsigned_names_are_off_by_default():
    assert type(settings).model_fields["ALLOW_UNVERIFIED_REVIEWER"].default is False


def test_route_list_is_not_empty():
    assert len(ROUTES) > 25


@pytest.mark.parametrize("method,path", ROUTES)
def test_every_route_needs_sign_in(client, method, path):
    url = re.sub(r"\{\w+\}", str(uuid.uuid4()), path)
    assert client.request(method, url).status_code == 401


def test_health_stays_public(client):
    assert client.get("/api/v1/health").status_code == 200
