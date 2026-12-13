import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

# Base SQLite jetable et secrets de test, AVANT tout import de l'API
_TEST_DB = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-not-for-production-0123456789"
os.environ["ADMIN_EMAIL"] = "admin@test.ma"
os.environ["INTERNAL_API_KEY"] = "test-internal-key"
os.environ["PRELOAD_MODELS"] = "0"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402
from PIL import Image  # noqa: E402
from qdrant_client import QdrantClient  # noqa: E402

from search_engine.data import add_synthetic_price, build_search_text, clean  # noqa: E402
from search_engine.index import create_collection, upsert_products  # noqa: E402
from search_engine.search import SearchEngine  # noqa: E402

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




@pytest.fixture(autouse=True)
def fresh_db():
    """Chaque test repart d'une base vide."""
    from user_service.db import Base, engine as db_engine
    Base.metadata.drop_all(db_engine)
    Base.metadata.create_all(db_engine)
    yield
