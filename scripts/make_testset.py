"""Génère le jeu de test : requêtes texte (FR + EN) et requêtes image.

Usage : python scripts/make_testset.py [--text 100] [--image 50]
Sortie : data/eval/text_queries.csv, data/eval/image_queries.csv

On peut ajouter des requêtes écrites à la main dans data/eval/manual_queries.csv
(colonnes : query, lang, articleType, baseColour, gender) : evaluate.py les ajoute.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from search_engine.config import settings  # noqa: E402
from search_engine.evaluation import generate_image_queries, generate_text_queries  # noqa: E402

EVAL_DIR = settings.processed_dir.parent / "eval"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", type=int, default=100, help="Combinaisons (x2 : FR + EN)")
    parser.add_argument("--image", type=int, default=50)
    args = parser.parse_args()

    catalog = pd.read_parquet(settings.catalog_path)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    text = generate_text_queries(catalog, n_combos=args.text)
    image = generate_image_queries(catalog, n=args.image)
    text.to_csv(EVAL_DIR / "text_queries.csv", index=False)
    image.to_csv(EVAL_DIR / "image_queries.csv", index=False)
    print(f"{len(text)} requêtes texte ({len(text) // 2} combinaisons x FR/EN, {args.text} demandées), "
          f"{len(image)} requêtes image -> {EVAL_DIR}")
    print(text[["query_id", "query"]].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
