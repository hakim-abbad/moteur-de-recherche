"""Tests des métriques et de l'évaluation (petit catalogue + faux encodeur de conftest.py)."""
import pandas as pd
import pytest

from search_engine.evaluation import (MethodRun, dcg, evaluate, generate_text_queries, grade,
                                      metrics, query_en, query_fr, to_markdown)


def test_french_agreement():
    assert query_fr("Dresses", "Blue", "Women") == "robe bleue pour femme"
    assert query_fr("Sports Shoes", "Black", "Men") == "chaussures de sport noires pour homme"
    assert query_fr("Tshirts", "Navy Blue", "Unisex") == "t-shirt bleu marine"
    assert query_en("Dresses", "Blue", "Women") == "blue dress for women"


def test_grade():
    q = {"articleType": "Dresses", "baseColour": "Blue", "gender": "Women"}
    assert grade({"articleType": "Dresses", "baseColour": "Blue", "gender": "Women"}, q) == 2
    assert grade({"articleType": "Dresses", "baseColour": "Red", "gender": "Unisex"}, q) == 1
    assert grade({"articleType": "Dresses", "baseColour": "Blue", "gender": "Men"}, q) == 0
    assert grade({"articleType": "Tops", "baseColour": "Blue", "gender": "Women"}, q) == 0


def test_metrics_perfect_and_empty():
    ideal = [2, 2, 1]
    m = metrics([2, 2, 1], ideal)
    assert m["ndcg@10"] == pytest.approx(1.0) and m["mrr"] == 1.0 and m["p@10"] == 0.2
    m = metrics([0, 0, 0], ideal)
    assert m["ndcg@10"] == 0.0 and m["mrr"] == 0.0 and m["hit@10"] == 0.0
    assert metrics([0, 2], ideal)["mrr"] == 0.5
    assert dcg([2]) == pytest.approx(3.0)


def test_generate_text_queries_pairs_fr_en(catalog):
    q = generate_text_queries(catalog, n_combos=10, min_products=1)
    assert set(q["lang"]) == {"fr", "en"} and len(q) == 2 * 3


def test_evaluate_end_to_end(engine):
    queries = pd.DataFrame([
        {"query_id": "t0_en", "type": "text", "lang": "en", "query": "blue dress",
         "articleType": "Dresses", "baseColour": "Blue", "gender": "Women", "product_id": None},
        {"query_id": "i0", "type": "image", "lang": "image",
         "query": engine.catalog.loc[1, "image_path"], "product_id": 1,
         "articleType": "Dresses", "baseColour": "Blue", "gender": "Women"},
    ])
    methods = [MethodRun("vector", "text", lambda q: engine.search_text(q, limit=10)),
               MethodRun("bm25", "text", lambda q: engine.search_bm25(q, limit=10)),
               MethodRun("image", "image", lambda q: engine.search_image(q, limit=11))]
    res = evaluate(engine, queries, methods)
    vec = res.per_query[res.per_query["method"] == "vector"].iloc[0]
    assert vec["mrr"] == 1.0 and vec["ndcg@10"] == pytest.approx(1.0)
    img = res.per_query[res.per_query["method"] == "image"].iloc[0]
    assert "Blue Summer Dress" not in img["top5"]  # la photo requête est exclue
    assert set(res.summary["method"]) == {"vector", "bm25", "image"}
    assert to_markdown(res.summary).startswith("| type |")
