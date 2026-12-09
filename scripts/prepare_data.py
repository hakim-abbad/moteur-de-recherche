"""Étape 1 : nettoie le catalogue et l'enregistre dans data/processed/catalog.parquet.

Usage : python scripts/prepare_data.py [--limit 2000]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from search_engine.config import settings  # noqa: E402
from search_engine.data import prepare_catalog  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None,
                        help="Nombre max de produits (utile pour tester vite sur CPU)")
    args = parser.parse_args()

    catalog = prepare_catalog(settings.data_dir)
    if args.limit:
        # Échantillon stratifié par catégorie pour garder de la diversité
        # (groupby().sample garde toutes les colonnes, contrairement à groupby().apply avec pandas récent)
        frac = min(1.0, args.limit / len(catalog))
        catalog = (catalog.groupby("masterCategory", group_keys=False)
                   .sample(frac=frac, random_state=42)
                   .reset_index(drop=True))

    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    catalog.to_parquet(settings.catalog_path, index=False)
    print(f"{len(catalog)} produits enregistrés dans {settings.catalog_path}")
    print(catalog["masterCategory"].value_counts().to_string())


if __name__ == "__main__":
    main()
