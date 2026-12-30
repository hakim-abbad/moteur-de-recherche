"""Service utilisateurs (FastAPI) : comptes, historique, retours, statistiques.

Lancer (depuis la racine du projet) :
    uvicorn user_service.main:app --app-dir src --port 8001 --reload
Documentation : http://localhost:8001/docs
"""
from __future__ import annotations

import logging
import socket
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .db import SessionLocal, init_db
from .metrics import setup_metrics
from .routes import router
from .settings import settings

logging.basicConfig(level=settings.log_level,
                    format="%(asctime)s %(levelname)s user-service %(name)s : %(message)s")
log = logging.getLogger("user_service")
INSTANCE = socket.gethostname()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    log.info("Service utilisateurs prêt (instance %s)", INSTANCE)
    yield


app = FastAPI(title="Service utilisateurs",
              description="Comptes (JWT), historique des recherches, retours de pertinence, statistiques.",
              version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","),
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
setup_metrics(app)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    t0 = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Instance"] = INSTANCE
    log.info("%s %s -> %d (%.0f ms)", request.method, request.url.path, response.status_code,
             1000 * (time.perf_counter() - t0))
    return response


@app.get("/health", tags=["système"])
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "user-service", "instance": INSTANCE}
