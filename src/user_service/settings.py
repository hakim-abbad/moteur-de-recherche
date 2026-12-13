"""Configuration du service utilisateurs (pydantic-settings : variables d'environnement / .env)."""
from __future__ import annotations

import secrets
from pathlib import Path

from pydantic import Field, PrivateAttr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Racine du projet (ce service ne dépend pas du moteur de recherche)
ROOT = Path(__file__).resolve().parents[2]


class UserServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = ""  # vide -> SQLite dans data/app.db
    jwt_secret: str = ""  # vide -> clé temporaire (développement seulement)
    jwt_expire_min: int = Field(120, ge=1)
    admin_email: str = ""
    # Clé partagée entre microservices : protège les routes /internal/*
    internal_api_key: str = "dev-internal-key"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"
    _temporary_secret: bool = PrivateAttr(False)

    def model_post_init(self, __context) -> None:
        if not self.jwt_secret:
            # Développement seulement : les jetons deviennent invalides au redémarrage
            self.jwt_secret = secrets.token_urlsafe(48)
            self._temporary_secret = True

    @property
    def temporary_secret(self) -> bool:
        return self._temporary_secret

    @field_validator("admin_email")
    @classmethod
    def lower(cls, v: str) -> str:
        return v.strip().lower()

    @property
    def effective_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        path = ROOT / "data" / "app.db"
        path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{path.as_posix()}"


settings = UserServiceSettings()
