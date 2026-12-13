"""Tests du service utilisateurs : comptes, historique, retours, droits d'accès, route interne."""
import pytest
from fastapi.testclient import TestClient

from user_service.main import app

KEY = {"X-Internal-Key": "test-internal-key"}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def register(client, email="hakim@emsi.ma", password="motdepasse1"):
    r = client.post("/auth/register", json={"email": email, "password": password,
                                            "full_name": "Test"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def record(client, headers, query="dress", method="hybrid", kind="text", **extra):
    """Ce que fait le service de recherche après une recherche."""
    body = {"kind": kind, "query": query, "method": method, "result_ids": [1, 2], "latency_ms": 12.3}
    body.update(extra)
    r = client.post("/internal/searches", json=body, headers={**headers, **KEY})
    assert r.status_code == 201, r.text
    return r.json()["search_id"]


def test_health(client):
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["service"] == "user-service"


def test_register_login_me(client):
    h = register(client, email="Hakim@EMSI.ma")
    assert client.get("/auth/me", headers=h).json()["email"] == "hakim@emsi.ma"
    r = client.post("/auth/login", json={"email": "hakim@emsi.ma", "password": "motdepasse1"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "user"
    r = client.post("/auth/token", data={"username": "hakim@emsi.ma", "password": "motdepasse1"})
    assert r.status_code == 200 and r.json()["token_type"] == "bearer"


@pytest.mark.parametrize("body", [
    {"email": "pas-un-email", "password": "motdepasse1"},
    {"email": "a@b.ma", "password": "court"},
])
def test_register_validation(client, body):
    assert client.post("/auth/register", json=body).status_code == 422


def test_duplicate_and_wrong_password(client):
    register(client)
    assert client.post("/auth/register", json={"email": "hakim@emsi.ma",
                                               "password": "autremotdepasse"}).status_code == 409
    r = client.post("/auth/login", json={"email": "hakim@emsi.ma", "password": "mauvais!!"})
    assert r.status_code == 401


def test_password_is_hashed(client):
    register(client)
    from user_service.db import SessionLocal, User
    with SessionLocal() as db:
        user = db.query(User).one()
        assert user.password_hash != "motdepasse1" and user.password_hash.startswith("$2")


def test_protected_routes_need_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/me/history").status_code == 401
    assert client.post("/feedback", json={"product_id": 1, "relevant": True}).status_code == 401
    bad = {"Authorization": "Bearer abc.def.ghi"}
    assert client.get("/auth/me", headers=bad).status_code == 401


def test_internal_route_requires_key_and_token(client):
    h = register(client)
    body = {"kind": "text", "query": "dress", "method": "hybrid"}
    assert client.post("/internal/searches", json=body, headers=h).status_code == 403
    bad_key = {**h, "X-Internal-Key": "mauvaise-cle"}
    assert client.post("/internal/searches", json=body, headers=bad_key).status_code == 403
    assert client.post("/internal/searches", json=body, headers=KEY).status_code == 401


def test_history(client):
    h = register(client)
    sid = record(client, h, query="blue dress", method="vector", filters={"category": "Apparel"})
    record(client, h, query="photo.png", method="image", kind="image")
    history = client.get("/me/history", headers=h).json()
    assert [x["kind"] for x in history] == ["image", "text"]
    text = history[1]
    assert text["id"] == sid and text["query"] == "blue dress" and text["n_results"] == 2
    assert text["filters"] == {"category": "Apparel"}
    assert client.delete("/me/history", headers=h).status_code == 204
    assert client.get("/me/history", headers=h).json() == []


def test_history_is_private(client):
    h1 = register(client, "a@emsi.ma")
    h2 = register(client, "b@emsi.ma")
    record(client, h1)
    assert len(client.get("/me/history", headers=h1).json()) == 1
    assert client.get("/me/history", headers=h2).json() == []


def test_feedback(client):
    h1 = register(client, "a@emsi.ma")
    h2 = register(client, "b@emsi.ma")
    sid = record(client, h1)
    r = client.post("/feedback", json={"product_id": 1, "relevant": True, "search_id": sid}, headers=h1)
    assert r.status_code == 200 and r.json()["relevant"] is True
    r2 = client.post("/feedback", json={"product_id": 1, "relevant": False, "search_id": sid}, headers=h1)
    assert r2.json()["id"] == r.json()["id"] and r2.json()["relevant"] is False
    # impossible de noter la recherche de quelqu'un d'autre
    assert client.post("/feedback", json={"product_id": 1, "relevant": True, "search_id": sid},
                       headers=h2).status_code == 404


def test_admin_stats_requires_admin(client):
    user = register(client, "user@emsi.ma")
    assert client.get("/admin/stats", headers=user).status_code == 403
    admin = register(client, "admin@test.ma")  # ADMIN_EMAIL des tests
    sid = record(client, user, method="hybrid")
    client.post("/feedback", json={"product_id": 1, "relevant": True, "search_id": sid}, headers=user)
    stats = client.get("/admin/stats", headers=admin).json()
    assert stats["users"] == 2 and stats["searches"] == 1 and stats["feedback"] == 1
    assert stats["by_method"][0]["method"] == "hybrid"
    assert stats["by_method"][0]["relevant_rate"] == 1.0
