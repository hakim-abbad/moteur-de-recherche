"""Tests rapides, sans télécharger de modèle : un faux encodeur remplace CLIP."""
from search_engine.search import Filters, rrf_fuse

def test_clean_removes_invalid_rows(catalog):
    assert len(catalog) == 3
    assert catalog["price_mad"].between(29, 1499).all()


def test_rrf_prefers_items_ranked_high_everywhere():
    fused = rrf_fuse([[1, 2, 3], [2, 1, 3]])
    assert [pid for pid, _ in fused][:2] in ([1, 2], [2, 1])
    assert fused[-1][0] == 3


def test_text_search_finds_dress(engine):
    assert engine.search_text("blue dress", limit=1)[0].product_id == 1


def test_bm25_baseline(engine):
    assert engine.search_bm25("running shoes", limit=1)[0].product_id == 2


def test_filters_apply(engine):
    res = engine.search_hybrid("dress", Filters(master_category="Footwear"), limit=3)
    assert res and all(r.payload["masterCategory"] == "Footwear" for r in res)


def test_image_search(engine, catalog):
    path = catalog.loc[catalog["id"] == 3, "image_path"].iloc[0]
    assert engine.search_image(path, limit=1)[0].product_id == 3


def test_weighted_rrf_lowers_second_ranking():
    # Sans poids, 9 (1er de la 2e liste) passerait devant 2 ; avec un faible poids, non.
    fused = rrf_fuse([[1, 2, 3], [9]], weights=[1.0, 0.3])
    order = [pid for pid, _ in fused]
    assert order.index(2) < order.index(9)


def test_similar_products_uses_stored_vector(engine):
    res = engine.similar_products(1, limit=2)
    assert res and all(r.product_id != 1 for r in res)


def test_get_product(engine):
    assert engine.get_product(2)["articleType"] == "Sports Shoes"
    assert engine.get_product(999) is None
