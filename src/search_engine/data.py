"""Chargement et nettoyage du catalogue Fashion Product Images (Kaggle).

Fichiers attendus dans settings.data_dir :
  - styles.csv  (id, gender, masterCategory, subCategory, articleType,
                 baseColour, season, year, usage, productDisplayName)
  - images/<id>.jpg
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = [
    "id", "gender", "masterCategory", "subCategory", "articleType",
    "baseColour", "season", "year", "usage", "productDisplayName",
]

# Le jeu de données ne contient pas de prix : on génère un prix synthétique
# cohérent par type d'article (fourchette en MAD). Limite à documenter dans le rapport.
PRICE_RANGES_MAD = {
    "Apparel": (99, 899),
    "Footwear": (199, 1499),
    "Accessories": (49, 1299),
    "Personal Care": (29, 499),
}
DEFAULT_PRICE_RANGE = (49, 799)


def load_styles(data_dir: Path) -> pd.DataFrame:
    """Lit styles.csv en ignorant les rares lignes mal formées du fichier Kaggle."""
    path = Path(data_dir) / "styles.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} introuvable. Télécharge le jeu 'Fashion Product Images (Small)' "
            "sur Kaggle et décompresse-le dans data/raw/ (voir README)."
        )
    df = pd.read_csv(path, on_bad_lines="skip")
    missing = set(REQUIRED_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Colonnes manquantes dans styles.csv : {sorted(missing)}")
    return df[REQUIRED_COLUMNS]


def clean(df: pd.DataFrame, images_dir: Path) -> pd.DataFrame:
    """Supprime les produits sans nom ou sans image, normalise les textes."""
    out = df.copy()
    out = out.dropna(subset=["id", "productDisplayName", "masterCategory", "articleType"])
    out["id"] = out["id"].astype(int)
    out = out.drop_duplicates(subset="id")

    text_cols = ["gender", "masterCategory", "subCategory", "articleType",
                 "baseColour", "season", "usage", "productDisplayName"]
    for col in text_cols:
        out[col] = out[col].fillna("").astype(str).str.strip()

    out["image_path"] = out["id"].map(lambda i: str(Path(images_dir) / f"{i}.jpg"))
    out = out[out["image_path"].map(lambda p: Path(p).exists())]
    return out.reset_index(drop=True)


def add_synthetic_price(df: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """Ajoute une colonne price_mad reproductible (même seed = mêmes prix)."""
    rng = np.random.default_rng(seed)
    out = df.copy()

    def draw(category: str) -> float:
        low, high = PRICE_RANGES_MAD.get(category, DEFAULT_PRICE_RANGE)
        return float(round(rng.uniform(low, high) / 10) * 10 - 1)  # ex. 349, 599

    out["price_mad"] = [draw(c) for c in out["masterCategory"]]
    out["price_is_synthetic"] = True
    return out


def build_search_text(row: pd.Series) -> str:
    """Texte utilisé par l'encodeur et par BM25 : nom + attributs utiles."""
    parts = [row["productDisplayName"], row["articleType"], row["baseColour"],
             row["gender"], row["usage"], row["season"]]
    return " | ".join(p for p in parts if p)


def prepare_catalog(data_dir: Path) -> pd.DataFrame:
    df = load_styles(data_dir)
    df = clean(df, Path(data_dir) / "images")
    df = add_synthetic_price(df)
    df["search_text"] = df.apply(build_search_text, axis=1)
    return df
