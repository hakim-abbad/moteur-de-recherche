"""Configuration du moteur, externalisée : variables d'environnement (ou fichier .env)
lues et validées au démarrage par pydantic-settings."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", frozen=True)

    data_dir: Path = Path("data/raw/fashion-product-images-small")
    processed_dir: Path = Path("data/processed")
    qdrant_path: Path = Path("qdrant_storage")
    # Si QDRANT_URL est défini (ex. http://qdrant:6333 dans Docker), on utilise le serveur ;
    # sinon Qdrant tourne en mode local, dans le dossier qdrant_storage/.
    qdrant_url: Optional[str] = None
    collection_name: str = "products"
    # Les deux modèles partagent le même espace vectoriel :
    # images avec CLIP, textes (multilingues, dont le français) avec la version multilingue.
    image_model: str = "clip-ViT-B-32"
    text_model: str = "sentence-transformers/clip-ViT-B-32-multilingual-v1"
    vector_size: int = 512

    @field_validator("data_dir", "processed_dir", "qdrant_path")
    @classmethod
    def relative_to_root(cls, v: Path) -> Path:
        return v if v.is_absolute() else ROOT / v

    @field_validator("qdrant_url")
    @classmethod
    def empty_is_none(cls, v: Optional[str]) -> Optional[str]:
        return v or None

    @property
    def catalog_path(self) -> Path:
        return self.processed_dir / "catalog.parquet"

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"


settings = Settings()
