"""Évalue les méthodes de recherche sur le jeu de test et écrit le rapport.

Usage :
  python scripts/evaluate.py                              # BM25, vectoriel, hybride, image
  python scripts/evaluate.py --bm25-weights 0 0.3 0.5 1   # + variantes de l'hybride (réglage)
  python scripts/evaluate.py --limit 20                   # essai rapide sur 20 requêtes

Sorties : data/eval/per_query.csv, data/eval/summary.csv, data/eval/metrics.json (lu par
`dvc metrics show`), data/eval/methods.csv (graphique `dvc plots show`), docs/EVALUATION.md
Attention : en mode Qdrant local, arrêter l'API avant (un seul processus à la fois).
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from search_engine.config import settings  # noqa: E402
from search_engine.evaluation import (MethodRun, evaluate, to_markdown,  # noqa: E402
                                      worst_queries)
from search_engine.index import get_client  # noqa: E402
from search_engine.search import SearchEngine  # noqa: E402

EVAL_DIR = settings.processed_dir.parent / "eval"
CANDIDATES = 50


def load_queries(limit: int | None) -> pd.DataFrame:
    text = pd.read_csv(EVAL_DIR / "text_queries.csv")
    manual_path = EVAL_DIR / "manual_queries.csv"
    if manual_path.exists():
        manual = pd.read_csv(manual_path)
        manual["type"] = "text"
        manual["query_id"] = [f"m{i:03d}_{l}" for i, l in enumerate(manual["lang"])]
        text = pd.concat([text, manual], ignore_index=True)
    image = pd.read_csv(EVAL_DIR / "image_queries.csv")
    if limit:
        text, image = text.head(limit), image.head(max(1, limit // 4))
    return pd.concat([text, image], ignore_index=True)


def write_dvc_outputs(per_query: pd.DataFrame) -> None:
    """Métriques par méthode (toutes langues confondues), suivies par DVC entre les versions."""
    g = per_query.groupby("method")
    by_method = g[["p@10", "ndcg@10", "mrr", "hit@10"]].mean().round(4)
    by_method["latency_p95_ms"] = g["latency_ms"].quantile(0.95).round(1)
    by_method["n_queries"] = g.size()
    metrics = {m: {k: (int(v) if k == "n_queries" else float(v)) for k, v in row.items()}
               for m, row in by_method.iterrows()}
    (EVAL_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    by_method.reset_index()[["method", "ndcg@10", "p@10", "mrr"]].to_csv(
        EVAL_DIR / "methods.csv", index=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bm25-weights", type=float, nargs="*", default=[])
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    catalog = pd.read_parquet(settings.catalog_path)
    client = get_client()
    n_indexed = client.count(settings.collection_name).count
    if n_indexed != len(catalog):
        sys.exit(f"Index incohérent : {n_indexed} produits dans Qdrant, {len(catalog)} dans "
                 "le catalogue. Relance d'abord : python scripts/build_index.py")
    engine = SearchEngine(client, catalog)
    queries = load_queries(args.limit)
    engine.encoder.encode_texts(["warm-up"])  # charge les modèles avant de mesurer le temps

    methods = [
        MethodRun("bm25", "text", lambda q: engine.search_bm25(q, limit=10)),
        MethodRun("vector", "text", lambda q: engine.search_text(q, limit=10, candidates=CANDIDATES)),
        MethodRun("hybrid", "text", lambda q: engine.search_hybrid(q, limit=10, candidates=CANDIDATES)),
        MethodRun("image", "image", lambda q: engine.search_image(q, limit=11)),
    ]
    for w in args.bm25_weights:
        methods.append(MethodRun(f"hybrid_bm25={w:g}", "text",
                                 lambda q, w=w: engine.search_hybrid(q, limit=10, candidates=CANDIDATES,
                                                                     bm25_weight=w)))

    print(f"{len(queries)} requêtes, {len(methods)} méthodes…", flush=True)
    res = evaluate(engine, queries, methods)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    res.per_query.to_csv(EVAL_DIR / "per_query.csv", index=False)
    res.summary.to_csv(EVAL_DIR / "summary.csv", index=False)
    write_dvc_outputs(res.per_query)

    report = [
        "# Résultats de l'évaluation",
        "",
        f"Généré le {datetime.now():%d/%m/%Y %H:%M} — {len(catalog)} produits, "
        f"{(queries['type'] == 'text').sum()} requêtes texte, {(queries['type'] == 'image').sum()} requêtes image.",
        "",
        "Pertinence : 2 = même type, même couleur, genre compatible ; 1 = même type, autre couleur.",
        "P@10, nDCG@10, MRR et Hit@10 sur les 10 premiers résultats ; temps par requête sur CPU.",
        "",
        "## Résumé",
        "",
        to_markdown(res.summary),
        "",
        "## Requêtes les moins bien servies",
    ]
    for m in ["bm25", "hybrid"]:
        if m in set(res.per_query["method"]):
            report += ["", f"### {m}", "", to_markdown(worst_queries(res.per_query, m))]
    (ROOT / "docs" / "EVALUATION.md").write_text("\n".join(report) + "\n", encoding="utf-8")

    print(res.summary.to_string(index=False))
    print(f"\nRapport : docs/EVALUATION.md ; détails : {EVAL_DIR / 'per_query.csv'}")


if __name__ == "__main__":
    main()
