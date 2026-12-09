"""Configuration centralisée, lue depuis les variables d'environnement (.env)."""
from dataclasses import dataclass
from pathlib import Path
import os

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    data_dir: Path = ROOT / os.getenv("DATA_DIR", "data/raw/fashion-product-images-small")
    processed_dir: Path = ROOT / os.getenv("PROCESSED_DIR", "data/processed")
    qdrant_path: Path = ROOT / os.getenv("QDRANT_PATH", "qdrant_storage")
    collection_name: str = os.getenv("COLLECTION_NAME", "products")
    # Les deux modèles partagent le même espace vectoriel :
    # images avec CLIP, textes (multilingues, dont le français) avec la version multilingue.
    image_model: str = os.getenv("IMAGE_MODEL", "clip-ViT-B-32")
    text_model: str = os.getenv("TEXT_MODEL", "sentence-transformers/clip-ViT-B-32-multilingual-v1")
    vector_size: int = 512

    @property
    def catalog_path(self) -> Path:
        return self.processed_dir / "catalog.parquet"


settings = Settings()
