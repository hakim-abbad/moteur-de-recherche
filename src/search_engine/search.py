"""Recherche : texte, image, mots-clés (BM25, solution de référence) et hybride.

Toutes les méthodes renvoient une liste de SearchResult triée du plus pertinent au moins pertinent.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd
from qdrant_client import QdrantClient, models
from rank_bm25 import BM25Okapi

from .config import settings
from .embeddings import MultimodalEncoder

RRF_K = 60  # constante classique de la fusion Reciprocal Rank Fusion
# Poids de la fusion hybride. Le catalogue est en anglais : BM25 rate les requêtes en
# français (ex. « robe » -> « bath robe »), donc il compte moins que les vecteurs.
HYBRID_VECTOR_WEIGHT = 1.0
HYBRID_BM25_WEIGHT = 0.3


@dataclass
class Filters:
    master_category: Optional[str] = None
    article_type: Optional[str] = None
    gender: Optional[str] = None
    colour: Optional[str] = None
    price_min: Optional[float] = None
    price_max: Optional[float] = None

    def to_qdrant(self) -> Optional[models.Filter]:
        must = []
        for key, value in [("masterCategory", self.master_category),
                           ("articleType", self.article_type),
                           ("gender", self.gender), ("baseColour", self.colour)]:
            if value:
                must.append(models.FieldCondition(key=key, match=models.MatchValue(value=value)))
        if self.price_min is not None or self.price_max is not None:
            must.append(models.FieldCondition(
                key="price_mad", range=models.Range(gte=self.price_min, lte=self.price_max)))
        return models.Filter(must=must) if must else None

    def mask(self, df: pd.DataFrame) -> pd.Series:
        """Même filtre, appliqué à un DataFrame (utilisé par BM25)."""
        m = pd.Series(True, index=df.index)
        for col, value in [("masterCategory", self.master_category),
                           ("articleType", self.article_type),
                           ("gender", self.gender), ("baseColour", self.colour)]:
            if value:
                m &= df[col] == value
        if self.price_min is not None:
            m &= df["price_mad"] >= self.price_min
        if self.price_max is not None:
            m &= df["price_mad"] <= self.price_max
        return m


@dataclass
class SearchResult:
    product_id: int
    score: float
    payload: dict = field(default_factory=dict)


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def rrf_fuse(rankings: list[list[int]], k: int = RRF_K,
             weights: Optional[list[float]] = None) -> list[tuple[int, float]]:
    """Fusionne plusieurs classements : score = somme de poids / (k + rang)."""
    weights = weights or [1.0] * len(rankings)
    scores: dict[int, float] = {}
    for ranking, w in zip(rankings, weights):
        for rank, pid in enumerate(ranking, start=1):
            scores[pid] = scores.get(pid, 0.0) + w / (k + rank)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


class SearchEngine:
    def __init__(self, client: QdrantClient, catalog: pd.DataFrame,
                 encoder: Optional[MultimodalEncoder] = None,
                 collection: str = settings.collection_name):
        self.client = client
        self.collection = collection
        self.encoder = encoder or MultimodalEncoder()
        self.catalog = catalog.set_index("id", drop=False)
        self._bm25 = BM25Okapi([tokenize(t) for t in self.catalog["search_text"]])
        self._ids = self.catalog["id"].to_numpy()

    # ---------- recherche vectorielle ----------
    def _query(self, vector: np.ndarray, using: str, filters: Optional[Filters],
               limit: int) -> list[SearchResult]:
        res = self.client.query_points(
            self.collection, query=vector.tolist(), using=using,
            query_filter=filters.to_qdrant() if filters else None,
            limit=limit, with_payload=True,
        )
        return [SearchResult(int(p.id), float(p.score), p.payload or {}) for p in res.points]

    def search_text(self, query: str, filters: Optional[Filters] = None,
                    limit: int = 10, candidates: int = 50) -> list[SearchResult]:
        """Texte -> vecteur, comparé aux images ET aux textes produits, puis fusion RRF."""
        candidates = max(candidates, limit)
        qv = self.encoder.encode_texts([query])[0]
        by_image = self._query(qv, "image", filters, candidates)
        by_text = self._query(qv, "text", filters, candidates)
        return self._fuse([by_image, by_text], limit)

    def search_image(self, image, filters: Optional[Filters] = None,
                     limit: int = 10) -> list[SearchResult]:
        """Photo (chemin ou PIL.Image) -> produits visuellement similaires."""
        qv = self.encoder.encode_images([image])[0]
        return self._query(qv, "image", filters, limit)

    def similar_products(self, product_id: int, limit: int = 10,
                         filters: Optional[Filters] = None) -> list[SearchResult]:
        """Produits visuellement proches, à partir du vecteur image déjà stocké dans Qdrant
        (pas besoin de ré-encoder la photo). Le produit lui-même est exclu."""
        if product_id not in self.catalog.index:
            raise KeyError(product_id)
        points = self.client.retrieve(self.collection, ids=[int(product_id)],
                                      with_vectors=["image"])
        if points and points[0].vector:
            vector = points[0].vector["image"] if isinstance(points[0].vector, dict) \
                else points[0].vector
            qv = np.asarray(vector, dtype=np.float32)
        else:  # vecteur absent : on ré-encode l'image
            qv = self.encoder.encode_images([self.catalog.loc[product_id, "image_path"]])[0]
        results = self._query(qv, "image", filters, limit + 1)
        return [r for r in results if r.product_id != product_id][:limit]

    def get_product(self, product_id: int) -> Optional[dict]:
        """Fiche d'un produit (None s'il n'existe pas)."""
        if product_id not in self.catalog.index:
            return None
        return self._payload(int(product_id))

    # ---------- solution de référence : mots-clés ----------
    def search_bm25(self, query: str, filters: Optional[Filters] = None,
                    limit: int = 10) -> list[SearchResult]:
        scores = self._bm25.get_scores(tokenize(query))
        if filters:
            scores = np.where(filters.mask(self.catalog).to_numpy(), scores, -np.inf)
        top = np.argsort(-scores)[:limit]
        return [SearchResult(int(self._ids[i]), float(scores[i]), self._payload(int(self._ids[i])))
                for i in top if np.isfinite(scores[i]) and scores[i] > 0]

    # ---------- hybride ----------
    def search_hybrid(self, query: str, filters: Optional[Filters] = None,
                      limit: int = 10, candidates: int = 50,
                      vector_weight: float = HYBRID_VECTOR_WEIGHT,
                      bm25_weight: float = HYBRID_BM25_WEIGHT) -> list[SearchResult]:
        """Vecteurs (image + texte) + BM25, fusionnés par RRF pondérée."""
        candidates = max(candidates, limit)
        vector_results = self.search_text(query, filters, limit=candidates, candidates=candidates)
        bm25_results = self.search_bm25(query, filters, limit=candidates)
        return self._fuse([vector_results, bm25_results], limit,
                          weights=[vector_weight, bm25_weight])

    # ---------- utilitaires ----------
    def _fuse(self, result_lists: list[list[SearchResult]], limit: int,
              weights: Optional[list[float]] = None) -> list[SearchResult]:
        fused = rrf_fuse([[r.product_id for r in lst] for lst in result_lists],
                         weights=weights)[:limit]
        return [SearchResult(pid, score, self._payload(pid)) for pid, score in fused]

    def _payload(self, pid: int) -> dict:
        row = self.catalog.loc[pid]
        return {"id": int(pid), "productDisplayName": row["productDisplayName"],
                "articleType": row["articleType"], "baseColour": row["baseColour"],
                "gender": row["gender"], "masterCategory": row["masterCategory"],
                "subCategory": row["subCategory"], "usage": row["usage"],
                "season": row["season"],
                "price_mad": float(row["price_mad"]), "image_path": row["image_path"]}
