"""Métriques Prometheus du service utilisateurs (route GET /metrics).

Mêmes métriques HTTP que le service de recherche (même nom, étiquette `service` différente),
pour que Grafana compare les deux services sur un seul graphique, plus des compteurs métier.
Chaque microservice garde son propre module : aucun code partagé entre les deux images.
"""
from __future__ import annotations

import time

from fastapi import FastAPI, Request, Response
from prometheus_client import (CONTENT_TYPE_LATEST, GC_COLLECTOR, PLATFORM_COLLECTOR,
                               PROCESS_COLLECTOR, CollectorRegistry, Counter, Histogram,
                               generate_latest)

# Registre propre au service (et non le registre global de prometheus_client) : les tests
# importent les deux services dans le même processus sans conflit de noms.
REGISTRY = CollectorRegistry()
for _collector in (PROCESS_COLLECTOR, PLATFORM_COLLECTOR, GC_COLLECTOR):  # CPU, mémoire, GC
    try:
        REGISTRY.register(_collector)
    except ValueError:
        pass
SERVICE = "user-service"

HTTP_REQUESTS = Counter(
    "http_requests_total", "Requêtes HTTP reçues",
    ["service", "method", "route", "status"], registry=REGISTRY)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds", "Durée de traitement des requêtes HTTP",
    ["service", "method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10), registry=REGISTRY)

REGISTRATIONS = Counter("users_registered_total", "Comptes créés", registry=REGISTRY)
LOGINS = Counter("user_logins_total", "Tentatives de connexion", ["result"],  # success | failure
                 registry=REGISTRY)
FEEDBACK = Counter("feedback_total", "Retours de pertinence reçus", ["relevant"],  # true | false
                   registry=REGISTRY)
SEARCHES_RECORDED = Counter("searches_recorded_total",
                            "Recherches enregistrées dans l'historique", ["kind"], registry=REGISTRY)


def setup_metrics(app: FastAPI) -> None:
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
            path = getattr(request.scope.get("route"), "path", "inconnue")
            HTTP_REQUESTS.labels(SERVICE, request.method, path, str(status)).inc()
            HTTP_LATENCY.labels(SERVICE, request.method, path).observe(time.perf_counter() - t0)

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)
