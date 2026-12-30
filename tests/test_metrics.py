"""Tests des métriques Prometheus exposées par les deux services (GET /metrics)."""
import httpx
import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from search_service import main as search_main
from search_service.user_client import UserServiceClient
from user_service.main import app as user_app


def samples(text: str) -> dict:
    """{(nom, étiquettes triées): valeur} pour toutes les séries de /metrics."""
    out = {}
    for family in text_string_to_metric_families(text):
        for s in family.samples:
            out[(s.name, tuple(sorted(s.labels.items())))] = s.value
    return out


def value(metrics: dict, name: str, **labels) -> float:
    return metrics.get((name, tuple(sorted(labels.items()))), 0.0)


@pytest.fixture
def search_client(engine, monkeypatch):
    def down(request):
        return httpx.Response(503)

    monkeypatch.setattr(search_main.holder, "engine", engine)
    monkeypatch.setattr(search_main.holder, "users", UserServiceClient(
        "http://user-service", "k", fail_max=2, reset_seconds=60,
        transport=httpx.MockTransport(down)))
    with TestClient(search_main.app) as c:
        yield c


def test_search_metrics(search_client):
    before = samples(search_client.get("/metrics").text)
    search_client.post("/search/text", json={"query": "blue dress", "method": "hybrid"})
    search_client.post("/search/text", json={"query": "blue dress", "method": "bm25"})
    search_client.get("/products/1")
    search_client.get("/products/999")
    after = samples(search_client.get("/metrics").text)

    def delta(name, **labels):
        return value(after, name, **labels) - value(before, name, **labels)

    assert delta("search_requests_total", kind="text", method="hybrid") == 1
    assert delta("search_duration_seconds_count", kind="text", method="bm25") == 1
    # Modèle de route et non l'URL réelle : pas une série par produit
    assert delta("http_requests_total", service="search-service", method="GET",
                 route="/products/{product_id}", status="200") == 1
    assert delta("http_requests_total", service="search-service", method="GET",
                 route="/products/{product_id}", status="404") == 1
    assert value(after, "catalog_products") == 3
    assert value(after, "user_service_breaker_state") == 0  # fermé
    assert not any(name == "http_requests_total" and dict(labels).get("route") == "/metrics"
                   for name, labels in after)


def test_breaker_and_degraded_metrics(search_client):
    before = samples(search_client.get("/metrics").text)
    auth = {"Authorization": "Bearer x"}
    for _ in range(3):  # service utilisateurs en panne : 2 échecs ouvrent le circuit
        r = search_client.post("/search/text", json={"query": "dress"}, headers=auth)
        assert r.headers["X-History"] == "degraded"
    after = samples(search_client.get("/metrics").text)
    assert value(after, "search_history_total", status="degraded") \
        - value(before, "search_history_total", status="degraded") == 3
    assert value(after, "user_service_breaker_state") == 2  # ouvert


def test_user_service_metrics():
    with TestClient(user_app) as c:
        before = samples(c.get("/metrics").text)
        c.post("/auth/register", json={"email": "m@emsi.ma", "password": "motdepasse1"})
        c.post("/auth/login", json={"email": "m@emsi.ma", "password": "motdepasse1"})
        c.post("/auth/login", json={"email": "m@emsi.ma", "password": "mauvais-mdp"})
        after = samples(c.get("/metrics").text)

    def delta(name, **labels):
        return value(after, name, **labels) - value(before, name, **labels)

    assert delta("users_registered_total") == 1
    assert delta("user_logins_total", result="success") == 1
    assert delta("user_logins_total", result="failure") == 1
    assert delta("http_requests_total", service="user-service", method="POST",
                 route="/auth/login", status="401") == 1
