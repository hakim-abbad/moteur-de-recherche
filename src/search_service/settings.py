"""Configuration du service de recherche (pydantic-settings : variables d'environnement / .env).
Les paramètres du moteur lui-même (Qdrant, modèles, données) sont dans search_engine/config.py."""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from search_engine.config import ROOT


class SearchServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # Adresse du service utilisateurs. Dans Docker Compose, « user-service » est résolu
    # par le DNS interne de Docker : pas besoin de connaître son adresse IP.
    user_service_url: str = "http://localhost:8001"
    internal_api_key: str = "dev-internal-key"
    # Appels au service utilisateurs : délais d'attente (secondes) et circuit breaker
    user_service_connect_timeout: float = Field(1.0, gt=0)
    user_service_timeout: float = Field(2.0, gt=0)
    breaker_fail_max: int = Field(3, ge=1)       # échecs consécutifs avant ouverture
    breaker_reset_seconds: float = Field(30, gt=0)  # durée d'ouverture avant un appel d'essai

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    preload_models: bool = True
    log_level: str = "INFO"


settings = SearchServiceSettings()
