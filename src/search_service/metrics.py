"""Métriques Prometheus du service de recherche.

Prometheus lit la route GET /metrics de chaque instance toutes les quelques secondes
(modèle « pull ») et garde l'historique des valeurs ; Grafana les affiche ensuite.

Trois types de métriques sont utilisés :
- Counter   : ne fait qu'augmenter (nombre de requêtes). Grafana en calcule le débit avec rate().
- Histogram : répartit des durées dans des tranches (buckets), ce qui permet de calculer
              les percentiles p50 / p95 avec histogram_quantile().
- Gauge     : valeur qui monte et descend (état du circuit breaker, nombre de produits).

Les étiquettes (labels) restent en nombre limité : on utilise le modèle de route
(/products/{product_id}) et jamais l'URL réelle, sinon chaque produit créerait une série.
"""
from __future__ import annotations

import time
from typing import Callable

from fastapi import FastAPI, Request, Response
from prometheus_client import (CONTENT_TYPE_LATEST, GC_COLLECTOR, PLATFORM_COLLECTOR,
                               PROCESS_COLLECTOR, CollectorRegistry, Counter, Gauge, Histogram,
                               generate_latest)

# Registre propre au service (et non le registre global de prometheus_client) : les tests
# importent les deux services dans le même processus sans conflit de noms.
REGISTRY = CollectorRegistry()
for _collector in (PROCESS_COLLECTOR, PLATFORM_COLLECTOR, GC_COLLECTOR):  # CPU, mémoire, GC
    try:
        REGISTRY.register(_collector)
    except ValueError:
        pass
SERVICE = "search-service"

HTTP_REQUESTS = Counter(
    "http_requests_total", "Requêtes HTTP reçues",
    ["service", "method", "route", "status"], registry=REGISTRY)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds", "Durée de traitement des requêtes HTTP",
    ["service", "method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10), registry=REGISTRY)

SEARCHES = Counter(
    "search_requests_total", "Recherches effectuées", ["kind", "method"], registry=REGISTRY)
SEARCH_LATENCY = Histogram(
    "search_duration_seconds", "Durée d'une recherche (encodage CLIP + Qdrant + fusion)",
    ["kind", "method"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1, 2, 5), registry=REGISTRY)
SEARCH_EMPTY = Counter(
    "search_empty_results_total", "Recherches sans aucun résultat", ["kind", "method"],
    registry=REGISTRY)
HISTORY = Counter(
    "search_history_total",
    "Résultat de l'enregistrement dans l'historique (recorded, anonymous, degraded)", ["status"],
    registry=REGISTRY)

BREAKER_STATE = Gauge(
    "user_service_breaker_state",
    "État du circuit breaker vers le service utilisateurs : 0 fermé, 1 demi-ouvert, 2 ouvert",
    registry=REGISTRY)
CATALOG_PRODUCTS = Gauge("catalog_products", "Nombre de produits dans le catalogue chargé",
                         registry=REGISTRY)

BREAKER_CODES = {"closed": 0, "half-open": 1, "open": 2}


def observe_search(kind: str, method: str, seconds: float, n_results: int) -> None:
    SEARCHES.labels(kind, method).inc()
    SEARCH_LATENCY.labels(kind, method).observe(seconds)
    if n_results == 0:
        SEARCH_EMPTY.labels(kind, method).inc()


def setup_metrics(app: FastAPI, *, breaker_state: Callable[[], str | None],
                  catalog_size: Callable[[], int]) -> None:
    """Ajoute le middleware de mesure et la route /metrics.
    Les jauges sont calculées au moment où Prometheus lit /metrics."""
    BREAKER_STATE.set_function(lambda: BREAKER_CODES.get(breaker_state() or "closed", 0))
    CATALOG_PRODUCTS.set_function(catalog_size)

    @app.middleware("http")
    async def prometheus_middleware(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        t0 = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            path = getattr(route, "path", "inconnue")  # modèle de route, ex. /products/{product_id}
            HTTP_REQUESTS.labels(SERVICE, request.method, path, str(status)).inc()
            HTTP_LATENCY.labels(SERVICE, request.method, path).observe(time.perf_counter() - t0)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)
