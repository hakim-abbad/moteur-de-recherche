"""Création de la collection Qdrant : deux vecteurs nommés par produit.

- "image" : vecteur CLIP de la photo du produit
- "text"  : vecteur du texte du produit (nom + attributs)
Le payload contient les champs filtrables (catégorie, couleur, prix…).
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from qdrant_client import QdrantClient, models

from .config import settings

PAYLOAD_COLUMNS = [
    "id", "productDisplayName", "gender", "masterCategory", "subCategory",
    "articleType", "baseColour", "season", "usage", "price_mad", "image_path",
]
KEYWORD_FIELDS = ["gender", "masterCategory", "subCategory", "articleType", "baseColour"]


def get_client() -> QdrantClient:
    """Qdrant serveur si QDRANT_URL est défini, sinon mode local (fichiers sur disque).

    Attention : en mode local, un seul processus peut ouvrir l'index à la fois
    (arrêter l'API avant de lancer l'évaluation, ou utiliser un serveur Qdrant).
    """
    if settings.qdrant_url:
        return QdrantClient(url=settings.qdrant_url, timeout=30)
    return QdrantClient(path=str(settings.qdrant_path))


def create_collection(client: QdrantClient, name: str = settings.collection_name) -> None:
    if client.collection_exists(name):
        client.delete_collection(name)
    vec = models.VectorParams(size=settings.vector_size, distance=models.Distance.COSINE)
    client.create_collection(name, vectors_config={"image": vec, "text": vec})
    # Index de payload : accélèrent les filtres sur un serveur Qdrant (sans effet en mode local)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        for field in KEYWORD_FIELDS:
            client.create_payload_index(name, field, models.PayloadSchemaType.KEYWORD)
        client.create_payload_index(name, "price_mad", models.PayloadSchemaType.FLOAT)


def upsert_products(client: QdrantClient, catalog: pd.DataFrame,
                    image_vectors: np.ndarray, text_vectors: np.ndarray,
                    name: str = settings.collection_name, batch_size: int = 256) -> None:
    assert len(catalog) == len(image_vectors) == len(text_vectors)
    for start in range(0, len(catalog), batch_size):
        chunk = catalog.iloc[start:start + batch_size]
        points = [
            models.PointStruct(
                id=int(row.id),
                vector={"image": image_vectors[start + i].tolist(),
                        "text": text_vectors[start + i].tolist()},
                payload={c: (row[c].item() if hasattr(row[c], "item") else row[c])
                         for c in PAYLOAD_COLUMNS},
            )
            for i, (_, row) in enumerate(chunk.iterrows())
        ]
        client.upsert(name, points=points)
