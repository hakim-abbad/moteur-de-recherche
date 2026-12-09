"""Étape 3 : essai rapide en ligne de commande, et comparaison des méthodes.

Exemples :
  python scripts/demo_search.py "robe bleue pour femme"
  python scripts/demo_search.py "chaussures de sport noires" --max-price 800
  python scripts/demo_search.py --image chemin/vers/photo.jpg
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from search_engine.config import settings  # noqa: E402
from search_engine.index import get_client  # noqa: E402
from search_engine.search import Filters, SearchEngine  # noqa: E402


def show(title, results):
    print(f"\n=== {title} ===")
    for i, r in enumerate(results, 1):
        p = r.payload
        print(f"{i:2d}. [{r.product_id}] {p.get('productDisplayName')} "
              f"| {p.get('baseColour')} | {p.get('price_mad', 0):.0f} MAD | score={r.score:.3f}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("query", nargs="?", default=None)
    parser.add_argument("--image", default=None)
    parser.add_argument("--category", default=None, help="ex. Apparel, Footwear")
    parser.add_argument("--min-price", type=float, default=None)
    parser.add_argument("--max-price", type=float, default=None)
    parser.add_argument("-k", type=int, default=5)
    args = parser.parse_args()

    engine = SearchEngine(get_client(), pd.read_parquet(settings.catalog_path))
    filters = Filters(master_category=args.category,
                      price_min=args.min_price, price_max=args.max_price)

    if args.image:
        show("Recherche par image", engine.search_image(args.image, filters, args.k))
    if args.query:
        show("BM25 (mots-clés, référence)", engine.search_bm25(args.query, filters, args.k))
        show("Vectoriel multimodal", engine.search_text(args.query, filters, args.k))
        show("Hybride (vecteurs + BM25)", engine.search_hybrid(args.query, filters, args.k))


if __name__ == "__main__":
    main()
