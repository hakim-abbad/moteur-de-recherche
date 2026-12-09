"""Tests rapides, sans télécharger de modèle : un faux encodeur remplace CLIP."""
import numpy as np
import pandas as pd
import pytest
from PIL import Image
from qdrant_client import QdrantClient

from search_engine.data import add_synthetic_price, build_search_text, clean
from search_engine.index import create_collection, upsert_products
from search_engine.search import Filters, SearchEngine, rrf_fuse

COLS = ["id", "gender", "masterCategory", "subCategory", "articleType",
        "baseColour", "season", "year", "usage", "productDisplayName"]


@pytest.fixture
def catalog(tmp_path):
    rows = [
        [1, "Women", "Apparel", "Topwear", "Dresses", "Blue", "Summer", 2020, "Casual", "Blue Summer Dress"],
        [2, "Men", "Footwear", "Shoes", "Sports Shoes", "Black", "Fall", 2019, "Sports", "Black Running Shoes"],
        [3, "Women", "Accessories", "Bags", "Handbags", "Brown", "Winter", 2018, "Casual", "Brown Leather Handbag"],
        [4, None, None, None, None, None, None, None, None, None],  # ligne invalide
    ]
    df = pd.DataFrame(rows, columns=COLS)
    images = tmp_path / "images"
    images.mkdir()
    for i in (1, 2, 3):
        Image.new("RGB", (8, 8), (i * 60, 0, 0)).save(images / f"{i}.jpg")
    out = add_synthetic_price(clean(df, images))
    out["search_text"] = out.apply(build_search_text, axis=1)
    return out


class FakeEncoder:
    """Vecteurs déterministes : un mot-clé connu -> une direction de l'espace."""
    KEYS = ["dress", "shoes", "handbag"]

    def _vec(self, text):
        v = np.full(512, 1e-3)
        for i, k in enumerate(self.KEYS):
            if k in text.lower():
                v[i] = 1.0
        return v / np.linalg.norm(v)

    def encode_texts(self, texts, batch_size=64):
        return np.vstack([self._vec(t) for t in texts])

    def encode_images(self, items, batch_size=32):
        out = []
        for x in items:
            name = str(x)
            idx = int(Path_stem(name)) - 1 if Path_stem(name).isdigit() else 0
            v = np.full(512, 1e-3)
            v[idx] = 1.0
            out.append(v / np.linalg.norm(v))
        return np.vstack(out)


def Path_stem(p):
    from pathlib import Path
    return Path(p).stem


@pytest.fixture
def engine(catalog):
    client = QdrantClient(":memory:")
    create_collection(client, "test")
    enc = FakeEncoder()
    upsert_products(client, catalog, enc.encode_images(catalog["image_path"]),
                    enc.encode_texts(catalog["search_text"].tolist()), name="test")
    return SearchEngine(client, catalog, encoder=enc, collection="test")


def test_clean_removes_invalid_rows(catalog):
    assert len(catalog) == 3
    assert catalog["price_mad"].between(29, 1499).all()


def test_rrf_prefers_items_ranked_high_everywhere():
    fused = rrf_fuse([[1, 2, 3], [2, 1, 3]])
    assert [pid for pid, _ in fused][:2] in ([1, 2], [2, 1])
    assert fused[-1][0] == 3


def test_text_search_finds_dress(engine):
    assert engine.search_text("blue dress", limit=1)[0].product_id == 1


def test_bm25_baseline(engine):
    assert engine.search_bm25("running shoes", limit=1)[0].product_id == 2


def test_filters_apply(engine):
    res = engine.search_hybrid("dress", Filters(master_category="Footwear"), limit=3)
    assert res and all(r.payload["masterCategory"] == "Footwear" for r in res)


def test_image_search(engine, catalog):
    path = catalog.loc[catalog["id"] == 3, "image_path"].iloc[0]
    assert engine.search_image(path, limit=1)[0].product_id == 3


def test_weighted_rrf_lowers_second_ranking():
    # Sans poids, 9 (1er de la 2e liste) passerait devant 2 ; avec un faible poids, non.
    fused = rrf_fuse([[1, 2, 3], [9]], weights=[1.0, 0.3])
    order = [pid for pid, _ in fused]
    assert order.index(2) < order.index(9)
