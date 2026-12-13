"""Évaluation du moteur : génération du jeu de test, métriques, exécution.

Jeu de test
-----------
Les requêtes sont générées à partir des attributs du catalogue (type d'article, couleur,
genre), en français ET en anglais pour les mêmes combinaisons : on peut ainsi comparer
les deux langues. La pertinence est notée automatiquement :
  - 2 (pertinent)          : même type, même couleur, genre compatible
  - 1 (partiellement)      : même type, genre compatible, autre couleur
  - 0                      : le reste
Requêtes image : la photo d'un produit du catalogue sert de requête ; ce produit est
exclu des résultats et la pertinence est jugée par rapport à ses attributs.

Métriques (sur les 10 premiers résultats)
-----------------------------------------
  - P@10    : part des résultats pertinents (note 2)
  - nDCG@10 : qualité de l'ordre, avec les notes 2 / 1 / 0
  - MRR     : 1 / rang du premier résultat pertinent
  - Hit@10  : au moins un résultat pertinent
Le rappel (Recall@10) n'est pas utilisé : une requête comme « t-shirt noir pour homme »
a des centaines de produits pertinents, 10 résultats ne peuvent pas tous les couvrir.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np
import pandas as pd

K = 10

# ---------- traductions pour les requêtes en français ----------
# nom, genre grammatical (m, f, mp, fp)
ARTICLES_FR = {
    "Tshirts": ("t-shirt", "m"), "Shirts": ("chemise", "f"),
    "Casual Shoes": ("chaussures décontractées", "fp"), "Watches": ("montre", "f"),
    "Sports Shoes": ("chaussures de sport", "fp"), "Kurtas": ("kurta", "f"),
    "Tops": ("haut", "m"), "Handbags": ("sac à main", "m"), "Heels": ("talons", "mp"),
    "Sunglasses": ("lunettes de soleil", "fp"), "Wallets": ("portefeuille", "m"),
    "Flip Flops": ("tongs", "fp"), "Sandals": ("sandales", "fp"), "Belts": ("ceinture", "f"),
    "Backpacks": ("sac à dos", "m"), "Socks": ("chaussettes", "fp"),
    "Formal Shoes": ("chaussures de ville", "fp"), "Jeans": ("jean", "m"),
    "Shorts": ("short", "m"), "Trousers": ("pantalon", "m"), "Flats": ("ballerines", "fp"),
    "Dresses": ("robe", "f"), "Sarees": ("sari", "m"),
    "Earrings": ("boucles d'oreilles", "fp"), "Track Pants": ("pantalon de survêtement", "m"),
    "Clutches": ("pochette", "f"), "Sweatshirts": ("sweat-shirt", "m"),
    "Caps": ("casquette", "f"), "Sweaters": ("pull", "m"), "Ties": ("cravate", "f"),
    "Jackets": ("veste", "f"), "Leggings": ("legging", "m"),
    "Nightdress": ("chemise de nuit", "f"),
}
ARTICLES_EN = {
    "Tshirts": "t-shirt", "Shirts": "shirt", "Casual Shoes": "casual shoes",
    "Watches": "watch", "Sports Shoes": "sports shoes", "Kurtas": "kurta", "Tops": "top",
    "Handbags": "handbag", "Heels": "heels", "Sunglasses": "sunglasses", "Wallets": "wallet",
    "Flip Flops": "flip flops", "Sandals": "sandals", "Belts": "belt", "Backpacks": "backpack",
    "Socks": "socks", "Formal Shoes": "formal shoes", "Jeans": "jeans", "Shorts": "shorts",
    "Trousers": "trousers", "Flats": "flats", "Dresses": "dress", "Sarees": "saree",
    "Earrings": "earrings", "Track Pants": "track pants", "Clutches": "clutch",
    "Sweatshirts": "sweatshirt", "Caps": "cap", "Sweaters": "sweater", "Ties": "tie",
    "Jackets": "jacket", "Leggings": "leggings", "Nightdress": "nightdress",
}
# formes : m, f, mp, fp (une seule valeur = invariable)
COLOURS_FR = {
    "Black": ("noir", "noire", "noirs", "noires"),
    "White": ("blanc", "blanche", "blancs", "blanches"),
    "Blue": ("bleu", "bleue", "bleus", "bleues"),
    "Brown": ("marron",), "Grey": ("gris", "grise", "gris", "grises"),
    "Red": ("rouge", "rouge", "rouges", "rouges"),
    "Green": ("vert", "verte", "verts", "vertes"),
    "Pink": ("rose", "rose", "roses", "roses"), "Navy Blue": ("bleu marine",),
    "Purple": ("violet", "violette", "violets", "violettes"),
    "Silver": ("argenté", "argentée", "argentés", "argentées"),
    "Yellow": ("jaune", "jaune", "jaunes", "jaunes"),
    "Beige": ("beige", "beige", "beiges", "beiges"),
    "Gold": ("doré", "dorée", "dorés", "dorées"), "Maroon": ("bordeaux",),
    "Orange": ("orange",), "Olive": ("vert olive",), "Cream": ("crème",),
}
GENDER_FR = {"Men": "pour homme", "Women": "pour femme", "Boys": "pour garçon",
             "Girls": "pour fille", "Unisex": ""}
GENDER_EN = {"Men": "for men", "Women": "for women", "Boys": "for boys",
             "Girls": "for girls", "Unisex": ""}
GRAMMAR_INDEX = {"m": 0, "f": 1, "mp": 2, "fp": 3}


def colour_fr(colour: str, grammar: str) -> str:
    forms = COLOURS_FR[colour]
    return forms[0] if len(forms) == 1 else forms[GRAMMAR_INDEX[grammar]]


def query_fr(article: str, colour: str, gender: str) -> str:
    noun, grammar = ARTICLES_FR[article]
    return " ".join(p for p in [noun, colour_fr(colour, grammar), GENDER_FR[gender]] if p)


def query_en(article: str, colour: str, gender: str) -> str:
    return " ".join(p for p in [colour.lower(), ARTICLES_EN[article], GENDER_EN[gender]] if p)


# ---------- jeu de test ----------
def generate_text_queries(catalog: pd.DataFrame, n_combos: int = 100, min_products: int = 5,
                          seed: int = 42) -> pd.DataFrame:
    """n_combos combinaisons (type, couleur, genre) -> une requête FR + une requête EN."""
    c = catalog[catalog["articleType"].isin(ARTICLES_FR) & catalog["baseColour"].isin(COLOURS_FR)]
    combos = (c.groupby(["articleType", "baseColour", "gender"]).size()
              .reset_index(name="n_products"))
    combos = combos[combos["n_products"] >= min_products]
    combos = combos.sample(min(n_combos, len(combos)), random_state=seed)
    rows = []
    for i, r in enumerate(combos.itertuples(index=False)):
        for lang, build in (("fr", query_fr), ("en", query_en)):
            rows.append({"query_id": f"t{i:03d}_{lang}", "type": "text", "lang": lang,
                         "query": build(r.articleType, r.baseColour, r.gender),
                         "articleType": r.articleType, "baseColour": r.baseColour,
                         "gender": r.gender, "n_relevant": int(r.n_products)})
    return pd.DataFrame(rows)


def generate_image_queries(catalog: pd.DataFrame, n: int = 50, seed: int = 42) -> pd.DataFrame:
    """n produits (types fréquents) dont la photo sert de requête."""
    c = catalog[catalog["articleType"].isin(ARTICLES_FR)]
    sample = c.groupby("articleType", group_keys=False).sample(1, random_state=seed)
    sample = sample.sample(min(n, len(sample)), random_state=seed)
    if len(sample) < n:  # compléter avec des produits au hasard
        rest = c.drop(sample.index).sample(n - len(sample), random_state=seed)
        sample = pd.concat([sample, rest])
    return pd.DataFrame({
        "query_id": [f"i{i:03d}" for i in range(len(sample))], "type": "image", "lang": "image",
        "query": sample["image_path"].tolist(), "product_id": sample["id"].astype(int).tolist(),
        "articleType": sample["articleType"].tolist(),
        "baseColour": sample["baseColour"].tolist(), "gender": sample["gender"].tolist(),
    })


# ---------- pertinence et métriques ----------
def gender_ok(product_gender: str, wanted: str) -> bool:
    return wanted == "Unisex" or product_gender in (wanted, "Unisex")


def grade(product: dict, q: dict) -> int:
    if product["articleType"] != q["articleType"] or not gender_ok(product["gender"], q["gender"]):
        return 0
    return 2 if product["baseColour"] == q["baseColour"] else 1


def ideal_grades(catalog: pd.DataFrame, q: dict, exclude_id: Optional[int] = None) -> list[int]:
    """Meilleure liste possible des notes (pour normaliser nDCG)."""
    c = catalog
    if exclude_id is not None:
        c = c[c["id"] != exclude_id]
    same = c[(c["articleType"] == q["articleType"])
             & c["gender"].map(lambda g: gender_ok(g, q["gender"]))]
    n2 = int((same["baseColour"] == q["baseColour"]).sum())
    n1 = len(same) - n2
    return ([2] * min(n2, K) + [1] * min(n1, K))[:K]


def dcg(grades: list[int]) -> float:
    return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grades[:K]))


def metrics(grades: list[int], ideal: list[int]) -> dict:
    top = grades[:K]
    first = next((i for i, g in enumerate(top) if g == 2), None)
    idcg = dcg(ideal)
    return {"p@10": sum(g == 2 for g in top) / K,
            "ndcg@10": dcg(top) / idcg if idcg > 0 else 0.0,
            "mrr": 0.0 if first is None else 1.0 / (first + 1),
            "hit@10": float(first is not None)}


# ---------- exécution ----------
@dataclass
class MethodRun:
    name: str
    kind: str  # "text" ou "image"
    search: Callable  # (query) -> list[SearchResult]


@dataclass
class EvalResult:
    per_query: pd.DataFrame
    summary: pd.DataFrame
    details: list[dict] = field(default_factory=list)


def evaluate(engine, queries: pd.DataFrame, methods: list[MethodRun]) -> EvalResult:
    catalog = engine.catalog
    rows = []
    ideal_cache: dict[tuple, list[int]] = {}
    for q in queries.to_dict("records"):
        exclude = int(q["product_id"]) if q["type"] == "image" else None
        key = (q["articleType"], q["baseColour"], q["gender"], exclude)
        if key not in ideal_cache:
            ideal_cache[key] = ideal_grades(catalog, q, exclude)
        for m in methods:
            if m.kind != q["type"]:
                continue
            t0 = time.perf_counter()
            results = m.search(q["query"])
            ms = 1000 * (time.perf_counter() - t0)
            ids = [r.product_id for r in results if r.product_id != exclude][:K]
            products = [engine.get_product(pid) for pid in ids]
            grades = [grade(p, q) for p in products]
            rows.append({"query_id": q["query_id"], "type": q["type"], "lang": q["lang"],
                         "query": q["query"] if q["type"] == "text" else f"image:{exclude}",
                         "method": m.name, "latency_ms": ms, **metrics(grades, ideal_cache[key]),
                         "top5": " ; ".join(f"{p['productDisplayName']} [{g}]"
                                            for p, g in zip(products[:5], grades[:5]))})
    per_query = pd.DataFrame(rows)
    summary = summarize(per_query)
    return EvalResult(per_query, summary)


def summarize(per_query: pd.DataFrame) -> pd.DataFrame:
    g = per_query.groupby(["type", "lang", "method"])
    out = g[["p@10", "ndcg@10", "mrr", "hit@10"]].mean()
    out["latency_p50_ms"] = g["latency_ms"].median()
    out["latency_p95_ms"] = g["latency_ms"].quantile(0.95)
    out["n_queries"] = g.size()
    return out.reset_index()


def worst_queries(per_query: pd.DataFrame, method: str, n: int = 10) -> pd.DataFrame:
    """Requêtes les moins bien servies par une méthode (pour l'analyse des erreurs)."""
    d = per_query[per_query["method"] == method]
    return d.sort_values(["ndcg@10", "mrr"]).head(n)[["query_id", "query", "ndcg@10", "mrr", "top5"]]


def to_markdown(df: pd.DataFrame, floatfmt: str = ".3f") -> str:
    """Tableau Markdown sans dépendance externe (pandas.to_markdown demande tabulate)."""
    cols = list(df.columns)

    def fmt(v):
        if isinstance(v, (float, np.floating)):
            return format(v, floatfmt)
        return str(v).replace("|", "/")

    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)
