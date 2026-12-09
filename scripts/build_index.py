"""Étape 2 : calcule les vecteurs image et texte, puis remplit Qdrant.

Usage : python scripts/build_index.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from search_engine.config import settings  # noqa: E402
from search_engine.embeddings import MultimodalEncoder  # noqa: E402
from search_engine.index import create_collection, get_client, upsert_products  # noqa: E402


def main() -> None:
    catalog = pd.read_parquet(settings.catalog_path)
    encoder = MultimodalEncoder()

    t0 = time.perf_counter()
    image_vectors = encoder.encode_images(catalog["image_path"])
    t1 = time.perf_counter()
    text_vectors = encoder.encode_texts(catalog["search_text"].tolist())
    t2 = time.perf_counter()

    # Sauvegarde des vecteurs : évite de tout recalculer si on change seulement l'index
    np.save(settings.processed_dir / "image_vectors.npy", image_vectors)
    np.save(settings.processed_dir / "text_vectors.npy", text_vectors)

    client = get_client()
    create_collection(client)
    upsert_products(client, catalog, image_vectors, text_vectors)
    t3 = time.perf_counter()

    n = len(catalog)
    print(f"Produits indexés : {n}")
    print(f"Encodage images : {t1 - t0:.1f} s ({1000 * (t1 - t0) / n:.1f} ms/produit)")
    print(f"Encodage textes : {t2 - t1:.1f} s")
    print(f"Écriture Qdrant : {t3 - t2:.1f} s")


if __name__ == "__main__":
    main()
