"""Étape 2 : calcule les vecteurs image et texte, puis remplit Qdrant.

Usage :
  python scripts/build_index.py              # encode ce qui manque puis indexe
  python scripts/build_index.py --reuse      # réutilise les vecteurs .npy déjà calculés
  python scripts/build_index.py --chunk 2000 # taille des morceaux sauvegardés

L'encodage des images est fait par morceaux sauvegardés dans data/processed/chunks/ :
si le calcul est interrompu (≈ 44 000 images sur CPU), il reprend là où il s'était arrêté.

Écrit aussi data/processed/index_report.json (produits indexés, cible Qdrant, durées) :
c'est la sortie suivie par DVC, que Qdrant soit en mode local ou serveur (Docker, Airflow).
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from search_engine.config import settings  # noqa: E402
from search_engine.embeddings import MultimodalEncoder  # noqa: E402
from search_engine.index import create_collection, get_client, upsert_products  # noqa: E402


def encode_in_chunks(kind: str, items: list, encode, chunk: int, signature: str) -> np.ndarray:
    """Encode `items` par morceaux, chacun sauvegardé sur disque (reprise possible)."""
    chunk_dir = settings.processed_dir / "chunks" / f"{kind}_{signature}"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    parts = []
    n_chunks = (len(items) + chunk - 1) // chunk
    for c in range(n_chunks):
        path = chunk_dir / f"{c:04d}.npy"
        if path.exists():
            parts.append(np.load(path))
            continue
        t0 = time.perf_counter()
        vec = encode(items[c * chunk:(c + 1) * chunk])
        np.save(path, vec)
        parts.append(vec)
        dt = time.perf_counter() - t0
        print(f"  {kind} : morceau {c + 1}/{n_chunks} ({len(vec)} en {dt:.1f} s, "
              f"{1000 * dt / max(len(vec), 1):.1f} ms/élément)", flush=True)
    return np.vstack(parts).astype(np.float32)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse", action="store_true",
                        help="Réutiliser image_vectors.npy / text_vectors.npy s'ils correspondent")
    parser.add_argument("--chunk", type=int, default=2000)
    args = parser.parse_args()

    catalog = pd.read_parquet(settings.catalog_path)
    n = len(catalog)
    img_path = settings.processed_dir / "image_vectors.npy"
    txt_path = settings.processed_dir / "text_vectors.npy"
    # Signature : nombre de produits + premiers / derniers id (évite de mélanger deux catalogues)
    signature = f"{n}_{catalog['id'].iloc[0]}_{catalog['id'].iloc[-1]}"

    t0 = time.perf_counter()
    if args.reuse and img_path.exists() and txt_path.exists() \
            and len(np.load(img_path, mmap_mode="r")) == n:
        image_vectors, text_vectors = np.load(img_path), np.load(txt_path)
        print("Vecteurs réutilisés.")
    else:
        encoder = MultimodalEncoder()
        print(f"Encodage de {n} images…", flush=True)
        image_vectors = encode_in_chunks("image", catalog["image_path"].tolist(),
                                         encoder.encode_images, args.chunk, signature)
        t1 = time.perf_counter()
        print(f"Encodage images : {t1 - t0:.1f} s", flush=True)
        text_vectors = encode_in_chunks("text", catalog["search_text"].tolist(),
                                        encoder.encode_texts, args.chunk, signature)
        print(f"Encodage textes : {time.perf_counter() - t1:.1f} s", flush=True)
        # Sauvegarde des vecteurs : évite de tout recalculer si on change seulement l'index
        np.save(img_path, image_vectors)
        np.save(txt_path, text_vectors)

    t2 = time.perf_counter()
    client = get_client()
    create_collection(client)
    upsert_products(client, catalog, image_vectors, text_vectors)
    n_indexed = client.count(settings.collection_name).count
    client.close()
    if n_indexed != n:
        sys.exit(f"Index incomplet : {n_indexed} produits dans Qdrant au lieu de {n}")
    print(f"Produits indexés : {n}")
    print(f"Écriture Qdrant : {time.perf_counter() - t2:.1f} s")
    report = {"products": n, "collection": settings.collection_name,
              "qdrant": settings.qdrant_url or "local", "catalog_signature": signature,
              "vector_size": int(image_vectors.shape[1])}
    (settings.processed_dir / "index_report.json").write_text(json.dumps(report, indent=2),
                                                              encoding="utf-8")


if __name__ == "__main__":
    main()
