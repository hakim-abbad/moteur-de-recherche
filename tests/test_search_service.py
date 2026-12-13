"""Tests du service de recherche : petit catalogue, faux encodeur (conftest.py) et faux
service utilisateurs (httpx.MockTransport) pour tester les appels entre services."""
import io

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from search_service import main
from search_service.user_client import UserServiceClient


class FakeUserService:
    """Simule le service utilisateurs : répond normalement, refuse le jeton, ou tombe en panne."""

    def __init__(self):
        self.mode = "ok"  # ok | unauthorized | error | timeout
        self.calls = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if self.mode == "timeout":
            raise httpx.ConnectTimeout("délai dépassé", request=request)
        if self.mode == "error":
            return httpx.Response(503, json={"detail": "panne"})
        if self.mode == "unauthorized":
            return httpx.Response(401, json={"detail": "Jeton invalide"})
        return httpx.Response(201, json={"search_id": 42})


@pytest.fixture
def users():
    return FakeUserService()


@pytest.fixture
def client(engine, users, monkeypatch):
    monkeypatch.setattr(main.holder, "engine", engine)
    monkeypatch.setattr(main.holder, "users", UserServiceClient(
        "http://user-service", "test-internal-key", fail_max=3, reset_seconds=60,
        transport=httpx.MockTransport(users.handler)))
    with TestClient(main.app) as c:
        yield c


def png_bytes(colour=(200, 0, 0)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), colour).save(buf, format="PNG")
    return buf.getvalue()


PRODUCT_KEYS = {"id", "name", "article_type", "colour", "gender", "category",
                "price_mad", "image_url", "score"}


def test_health(client):
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["products"] == 3 and h["service"] == "search-service"
    assert h["user_service_breaker"] == "closed" and h["instance"]


def test_facets(client):
    f = client.get("/facets").json()
    assert f["categories"] == ["Accessories", "Apparel", "Footwear"]
    assert "Blue" in f["colours"] and f["price_min"] <= f["price_max"]


@pytest.mark.parametrize("method", ["hybrid", "vector", "bm25"])
def test_search_text_methods(client, method):
    r = client.post("/search/text", json={"query": "blue dress", "method": method, "limit": 2})
    assert r.status_code == 200
    body = r.json()
    assert body[0]["id"] == 1
    assert set(body[0]) == PRODUCT_KEYS
    assert body[0]["image_url"] == "/products/1/image"
    assert "X-Search-Time-Ms" in r.headers


def test_search_text_default_method_and_filters(client):
    r = client.post("/search/text", json={"query": "dress", "filters": {"category": "Footwear"}})
    assert r.status_code == 200
    assert r.json() and all(p["category"] == "Footwear" for p in r.json())


def test_search_text_price_filter(client, catalog):
    price = float(catalog.loc[catalog["id"] == 2, "price_mad"].iloc[0])
    r = client.post("/search/text", json={"query": "shoes", "method": "vector",
                                          "filters": {"price_min": price, "price_max": price}})
    assert [p["id"] for p in r.json()] == [2]


@pytest.mark.parametrize("payload", [
    {"query": ""},
    {"query": "   "},
    {"query": "x", "method": "magic"},
    {"query": "x", "limit": 0},
    {"query": "x", "limit": 1000},
    {"query": "x", "filters": {"price_min": 500, "price_max": 100}},
])
def test_search_text_validation(client, payload):
    assert client.post("/search/text", json=payload).status_code == 422


def test_search_image(client):
    files = {"image": ("photo.png", png_bytes(), "image/png")}
    r = client.post("/search/image", files=files, data={"limit": "2"})
    assert r.status_code == 200
    assert len(r.json()) == 2


def test_search_image_with_filters(client):
    files = {"image": ("photo.png", png_bytes(), "image/png")}
    r = client.post("/search/image", files=files, data={"category": "Accessories"})
    assert r.status_code == 200
    assert [p["category"] for p in r.json()] == ["Accessories"]


def test_search_image_rejects_bad_files(client):
    r = client.post("/search/image", files={"image": ("a.txt", b"hello", "text/plain")})
    assert r.status_code == 415
    r = client.post("/search/image", files={"image": ("a.png", b"not an image", "image/png")})
    assert r.status_code == 400
    r = client.post("/search/image", files={"image": ("a.png", png_bytes(), "image/png")},
                    data={"price_min": "500", "price_max": "100"})
    assert r.status_code == 422


def test_product_detail(client):
    p = client.get("/products/2").json()
    assert p["name"] == "Black Running Shoes" and p["score"] is None
    assert client.get("/products/999").status_code == 404


def test_similar_products(client):
    r = client.get("/products/1/similar", params={"limit": 2})
    assert r.status_code == 200
    ids = [p["id"] for p in r.json()]
    assert 1 not in ids and len(ids) == 2
    assert client.get("/products/999/similar").status_code == 404
    assert client.get("/products/1/similar", params={"limit": 0}).status_code == 422


def test_product_image(client):
    r = client.get("/products/3/image")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert client.get("/products/999/image").status_code == 404


def test_cors_for_vite(client):
    r = client.options("/search/text", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


AUTH = {"Authorization": "Bearer un-jeton"}


def test_anonymous_search_does_not_call_user_service(client, users):
    r = client.post("/search/text", json={"query": "dress"})
    assert r.status_code == 200 and r.headers["X-History"] == "anonymous"
    assert users.calls == [] and "X-Search-Id" not in r.headers
    assert r.headers["X-Instance"]


def test_logged_in_search_is_recorded(client, users):
    r = client.post("/search/text", json={"query": "blue dress", "method": "vector",
                                          "filters": {"category": "Apparel"}}, headers=AUTH)
    assert r.headers["X-History"] == "recorded" and r.headers["X-Search-Id"] == "42"
    sent = users.calls[0]
    assert sent.url.path == "/internal/searches"
    assert sent.headers["Authorization"] == "Bearer un-jeton"
    assert sent.headers["X-Internal-Key"] == "test-internal-key"
    body = __import__("json").loads(sent.content)
    assert body["query"] == "blue dress" and body["filters"] == {"category": "Apparel"}
    assert body["result_ids"][0] == 1


def test_invalid_token_is_rejected(client, users):
    users.mode = "unauthorized"
    assert client.post("/search/text", json={"query": "dress"}, headers=AUTH).status_code == 401


@pytest.mark.parametrize("failure", ["error", "timeout"])
def test_user_service_down_search_still_works_and_breaker_opens(client, users, failure):
    users.mode = failure
    for _ in range(3):  # fail_max = 3
        r = client.post("/search/text", json={"query": "dress"}, headers=AUTH)
        assert r.status_code == 200 and r.json()  # la recherche répond quand même
        assert r.headers["X-History"] == "degraded"
    assert client.get("/health").json()["user_service_breaker"] == "open"
    n = len(users.calls)
    # circuit ouvert : plus aucun appel au service en panne, réponse immédiate
    r = client.post("/search/text", json={"query": "dress"}, headers=AUTH)
    assert r.status_code == 200 and r.headers["X-History"] == "degraded"
    assert len(users.calls) == n


def test_breaker_closes_after_successful_trial_call(client, users):
    users.mode = "error"
    for _ in range(3):
        client.post("/search/text", json={"query": "dress"}, headers=AUTH)
    breaker = main.holder.users.breaker
    breaker.half_open()  # simule la fin du délai d'ouverture
    users.mode = "ok"
    r = client.post("/search/text", json={"query": "dress"}, headers=AUTH)
    assert r.headers["X-History"] == "recorded"
    assert client.get("/health").json()["user_service_breaker"] == "closed"


def test_invalid_token_does_not_open_breaker(client, users):
    users.mode = "unauthorized"
    for _ in range(5):
        client.post("/search/text", json={"query": "dress"}, headers=AUTH)
    assert client.get("/health").json()["user_service_breaker"] == "closed"
