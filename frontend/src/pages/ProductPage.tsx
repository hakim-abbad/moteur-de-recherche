import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, ApiError, imageUrl, Product } from "../api";
import ProductCard, { formatPrice } from "../components/ProductCard";

export default function ProductPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const [product, setProduct] = useState<Product | null>(null);
  const [similar, setSimilar] = useState<Product[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setProduct(null);
    setSimilar(null);
    setError(null);
    window.scrollTo(0, 0);
    api
      .product(id)
      .then(setProduct)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Erreur inattendue"));
    api
      .similar(id, 8)
      .then(setSimilar)
      .catch(() => setSimilar([]));
  }, [id]);

  if (error) return <p className="alert">{error}</p>;
  if (!product) return <p className="muted">Chargement…</p>;

  return (
    <div className="product-page">
      <button type="button" className="link-button back" onClick={() => navigate(-1)}>
        ← Retour
      </button>
      <div className="product">
        <div className="product-media">
          <img src={imageUrl(product)} alt={product.name} />
        </div>
        <div className="product-info">
          <p className="card-meta">
            {product.category} · {product.article_type}
          </p>
          <h1>{product.name}</h1>
          <p className="product-price">{formatPrice(product.price_mad)}</p>
          <dl>
            <dt>Couleur</dt>
            <dd>{product.colour}</dd>
            <dt>Genre</dt>
            <dd>{product.gender}</dd>
            <dt>Référence</dt>
            <dd>{product.id}</dd>
          </dl>
          <p className="muted small">Prix indicatif généré pour le projet (le jeu de données n'en contient pas).</p>
        </div>
      </div>

      <section>
        <h2>Produits visuellement similaires</h2>
        {similar === null ? (
          <p className="muted">Recherche des produits similaires…</p>
        ) : similar.length === 0 ? (
          <p className="muted">Aucun produit similaire trouvé.</p>
        ) : (
          <div className="grid">
            {similar.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
