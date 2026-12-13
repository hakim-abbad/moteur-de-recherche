"""Test de bout en bout : le service de recherche appelle le VRAI service utilisateurs
(en mémoire, via httpx.ASGITransport, sans réseau), comme Traefik le ferait en production."""
import httpx
import pytest
from fastapi.testclient import TestClient

from search_service import main as search_main
from search_service.user_client import UserServiceClient
from user_service.main import app as user_app


@pytest.fixture
def services(engine, monkeypatch):
    monkeypatch.setattr(search_main.holder, "engine", engine)
    monkeypatch.setattr(search_main.holder, "users", UserServiceClient(
        "http://user-service", "test-internal-key", transport=httpx.ASGITransport(app=user_app)))
    with TestClient(search_main.app) as search, TestClient(user_app) as users:
        yield search, users


def test_search_history_feedback_across_services(services):
    search, users = services
    token = users.post("/auth/register", json={"email": "hakim@emsi.ma",
                                               "password": "motdepasse1"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}

    r = search.post("/search/text", json={"query": "blue dress", "method": "vector"}, headers=auth)
    assert r.status_code == 200 and r.headers["X-History"] == "recorded"
    search_id = int(r.headers["X-Search-Id"])

    history = users.get("/me/history", headers=auth).json()
    assert history[0]["id"] == search_id and history[0]["query"] == "blue dress"
    assert history[0]["result_ids"][0] == r.json()[0]["id"]

    fb = users.post("/feedback", json={"product_id": r.json()[0]["id"], "relevant": True,
                                       "search_id": search_id}, headers=auth)
    assert fb.status_code == 200


def test_expired_or_forged_token_rejected_by_search(services):
    search, _ = services
    r = search.post("/search/text", json={"query": "dress"},
                    headers={"Authorization": "Bearer faux.jeton.jwt"})
    assert r.status_code == 401
