"""Service de recherche (FastAPI) : recherche texte / image, fiches produits, similaires.

Lancer (depuis la racine du projet) :
    uvicorn search_service.main:app --app-dir src --port 8000 --reload
Documentation : http://localhost:8000/docs

Routes :
    POST /search/text            recherche texte (hybrid | vector | bm25)
    POST /search/image           recherche par photo (multipart)
    GET  /products/{id}          fiche produit
    GET  /products/{id}/similar  produits visuellement similaires
    GET  /products/{id}/image    photo du produit
    GET  /facets                 valeurs possibles des filtres
    GET  /health                 état du service (et du circuit breaker)
    GET  /metrics                métriques Prometheus (voir metrics.py)

Si la requête porte un jeton JWT, la recherche est enregistrée dans l'historique par un appel
au service utilisateurs (voir user_client.py). En-têtes de réponse :
    X-Search-Time-Ms   temps de recherche
    X-Search-Id        identifiant de la recherche enregistrée (pour le retour de pertinence)
    X-History          recorded | anonymous | degraded (service utilisateurs indisponible)
    X-Instance         instance qui a répondu (utile pour voir l'équilibrage de charge)
"""
from __future__ import annotations

import io
import logging
import socket
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from search_engine.config import settings as engine_settings
from search_engine.search import SearchEngine, SearchResult

from .metrics import HISTORY, observe_search, setup_metrics
from .schemas import Facets, FiltersIn, Health, Product, TextSearchRequest
from .settings import settings
from .user_client import InvalidToken, UserServiceClient

logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s search-service %(name)s : %(message)s")
log = logging.getLogger("search_service")

INSTANCE = socket.gethostname()
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 Mo
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


class State:
    """Moteur chargé une seule fois. Le verrou protège Qdrant en mode local,
    qui n'est pas prévu pour des accès concurrents."""

    def __init__(self) -> None:
        self.engine: Optional[SearchEngine] = None
        self.users: Optional[UserServiceClient] = None
        self.lock = threading.Lock()


holder = State()


def load_engine() -> SearchEngine:
    from search_engine.index import get_client
    t0 = time.perf_counter()
    catalog = pd.read_parquet(engine_settings.catalog_path)
    engine = SearchEngine(get_client(), catalog)
    if settings.preload_models:
        # Charge les deux modèles CLIP au démarrage plutôt qu'à la première requête
        engine.encoder.encode_texts(["warm-up"])
        engine.encoder.encode_images([Image.new("RGB", (32, 32))])
    log.info("Moteur chargé : %d produits en %.1f s", len(catalog), time.perf_counter() - t0)
    return engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    if holder.users is None:  # les tests injectent leur propre client
        holder.users = UserServiceClient(
            settings.user_service_url, settings.internal_api_key,
            connect_timeout=settings.user_service_connect_timeout,
            timeout=settings.user_service_timeout, fail_max=settings.breaker_fail_max,
            reset_seconds=settings.breaker_reset_seconds)
    if holder.engine is None:  # les tests injectent leur propre moteur
        holder.engine = load_engine()
    log.info("Service de recherche prêt (instance %s)", INSTANCE)
    yield
    await holder.users.aclose()


app = FastAPI(
    title="Service de recherche multimodale",
    description="Recherche de produits par texte (français ou anglais) ou par photo : "
                "BM25, vectoriel CLIP et hybride (fusion RRF).",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Search-Time-Ms", "X-Search-Id", "X-History", "X-Instance"],
)


setup_metrics(app,
              breaker_state=lambda: holder.users.breaker_state if holder.users else None,
              catalog_size=lambda: len(holder.engine.catalog) if holder.engine is not None else 0)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Instance"] = INSTANCE
    log.info("%s %s -> %d (%.0f ms)", request.method, request.url.path, response.status_code,
             1000 * (time.perf_counter() - t0))
    return response


def get_engine() -> SearchEngine:
    if holder.engine is None:
        raise HTTPException(503, "Moteur de recherche pas encore chargé")
    return holder.engine


def get_users() -> UserServiceClient:
    assert holder.users is not None
    return holder.users


# ---------- conversion ----------
def to_product(engine: SearchEngine, pid: int, score: Optional[float] = None) -> Product:
    p = engine.get_product(pid)
    if p is None:
        raise HTTPException(404, f"Produit {pid} introuvable")
    return Product(id=pid, name=p["productDisplayName"], article_type=p["articleType"],
                   colour=p["baseColour"], gender=p["gender"], category=p["masterCategory"],
                   price_mad=p["price_mad"], image_url=f"/products/{pid}/image",
                   score=None if score is None else round(float(score), 6))


def to_products(engine: SearchEngine, results: list[SearchResult]) -> list[Product]:
    return [to_product(engine, r.product_id, r.score) for r in results]


async def record(users: UserServiceClient, authorization: Optional[str], response: Response,
                 *, kind: str, query: str, method: str, filters: FiltersIn,
                 results: list[SearchResult], latency_ms: float) -> None:
    """Enregistre la recherche via le service utilisateurs (mode dégradé si indisponible)."""
    try:
        res = await users.record_search(authorization, {
            "kind": kind, "query": query[:500], "method": method,
            "filters": filters.model_dump(exclude_none=True),
            "result_ids": [r.product_id for r in results], "latency_ms": round(latency_ms, 1)})
    except InvalidToken:
        raise HTTPException(401, "Jeton invalide ou expiré", headers={"WWW-Authenticate": "Bearer"})
    response.headers["X-History"] = res.status
    HISTORY.labels(res.status).inc()
    if res.search_id is not None:
        response.headers["X-Search-Id"] = str(res.search_id)


# ---------- routes ----------
@app.get("/health", response_model=Health, tags=["système"])
def health(engine: SearchEngine = Depends(get_engine), users: UserServiceClient = Depends(get_users)):
    return Health(status="ok", instance=INSTANCE, products=len(engine.catalog),
                  user_service_breaker=users.breaker_state)


@app.get("/facets", response_model=Facets, tags=["produits"])
def facets(engine: SearchEngine = Depends(get_engine)):
    c = engine.catalog

    def values(col: str) -> list[str]:
        return sorted(v for v in c[col].dropna().unique().tolist() if v)

    return Facets(categories=values("masterCategory"), article_types=values("articleType"),
                  genders=values("gender"), colours=values("baseColour"),
                  price_min=float(c["price_mad"].min()), price_max=float(c["price_mad"].max()))


@app.post("/search/text", response_model=list[Product], tags=["recherche"])
async def search_text(req: TextSearchRequest, response: Response,
                      engine: SearchEngine = Depends(get_engine),
                      users: UserServiceClient = Depends(get_users),
                      authorization: Optional[str] = Header(None)):
    t0 = time.perf_counter()
    query = req.query.strip()
    if not query:
        raise HTTPException(422, "La requête est vide")
    filters = req.filters.to_engine()
    search = {"hybrid": engine.search_hybrid, "vector": engine.search_text,
              "bm25": engine.search_bm25}[req.method]

    def run():
        with holder.lock:
            return search(query, filters, limit=req.limit)

    results = await run_in_threadpool(run)
    ms = 1000 * (time.perf_counter() - t0)
    observe_search("text", req.method, ms / 1000, len(results))
    response.headers["X-Search-Time-Ms"] = f"{ms:.1f}"
    await record(users, authorization, response, kind="text", query=query, method=req.method,
                 filters=req.filters, results=results, latency_ms=ms)
    log.info("texte method=%s q=%r -> %d résultats", req.method, query, len(results))
    return to_products(engine, results)


@app.post("/search/image", response_model=list[Product], tags=["recherche"])
async def search_image(
    response: Response,
    image: UploadFile = File(..., description="Photo JPEG, PNG ou WebP (10 Mo max)"),
    category: Optional[str] = Form(None),
    article_type: Optional[str] = Form(None),
    gender: Optional[str] = Form(None),
    colour: Optional[str] = Form(None),
    price_min: Optional[float] = Form(None),
    price_max: Optional[float] = Form(None),
    limit: int = Form(20, ge=1, le=100),
    engine: SearchEngine = Depends(get_engine),
    users: UserServiceClient = Depends(get_users),
    authorization: Optional[str] = Header(None),
):
    t0 = time.perf_counter()
    if image.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(415, f"Type non accepté : {image.content_type} (JPEG, PNG ou WebP)")
    data = await image.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image trop lourde (10 Mo max)")
    try:
        pil = Image.open(io.BytesIO(data))
        pil.load()
        pil = pil.convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "Fichier image illisible")
    try:
        filters = FiltersIn(category=category, article_type=article_type, gender=gender,
                            colour=colour, price_min=price_min, price_max=price_max)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False))

    def run():
        with holder.lock:
            return engine.search_image(pil, filters.to_engine(), limit=limit)

    results = await run_in_threadpool(run)
    ms = 1000 * (time.perf_counter() - t0)
    observe_search("image", "image", ms / 1000, len(results))
    response.headers["X-Search-Time-Ms"] = f"{ms:.1f}"
    await record(users, authorization, response, kind="image", query=image.filename or "image",
                 method="image", filters=filters, results=results, latency_ms=ms)
    log.info("image %s (%d octets) -> %d résultats", image.filename, len(data), len(results))
    return to_products(engine, results)


@app.get("/products/{product_id}", response_model=Product, tags=["produits"])
def get_product(product_id: int, engine: SearchEngine = Depends(get_engine)):
    return to_product(engine, product_id)


@app.get("/products/{product_id}/similar", response_model=list[Product], tags=["produits"])
def similar(product_id: int, response: Response,
            limit: int = Query(10, ge=1, le=50),
            engine: SearchEngine = Depends(get_engine)):
    t0 = time.perf_counter()
    if engine.get_product(product_id) is None:
        raise HTTPException(404, f"Produit {product_id} introuvable")
    with holder.lock:
        results = engine.similar_products(product_id, limit=limit)
    observe_search("similar", "image", time.perf_counter() - t0, len(results))
    response.headers["X-Search-Time-Ms"] = f"{1000 * (time.perf_counter() - t0):.1f}"
    return to_products(engine, results)


@app.get("/products/{product_id}/image", tags=["produits"],
         response_class=FileResponse, responses={200: {"content": {"image/jpeg": {}}}})
def product_image(product_id: int, engine: SearchEngine = Depends(get_engine)):
    if engine.get_product(product_id) is None:
        raise HTTPException(404, f"Produit {product_id} introuvable")
    # Dossier d'images configuré (marche aussi dans Docker), sinon chemin du catalogue
    path = engine_settings.images_dir / f"{product_id}.jpg"
    if not path.exists():
        path = Path(engine.catalog.loc[product_id, "image_path"])
    if not path.exists():
        raise HTTPException(404, "Image introuvable")
    return FileResponse(path, media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=86400"})
