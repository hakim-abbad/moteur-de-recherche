import { Link } from "react-router-dom";
import { imageUrl, Product } from "../api";
import FeedbackButtons from "./FeedbackButtons";

interface Props {
  product: Product;
  rank?: number;
  searchId?: number | null;
}

export const formatPrice = (mad: number) =>
  new Intl.NumberFormat("fr-MA", { maximumFractionDigits: 0 }).format(mad) + " MAD";

export default function ProductCard({ product, rank, searchId }: Props) {
  return (
    <article className="card">
      <Link to={`/produit/${product.id}`} className="card-link">
        <div className="card-media">
          <img src={imageUrl(product)} alt={product.name} loading="lazy" />
          {rank !== undefined && <span className="card-rank">{rank}</span>}
        </div>
        <div className="card-body">
          <p className="card-meta">
            {product.article_type} · {product.colour}
          </p>
          <h3 className="card-title">{product.name}</h3>
          <p className="card-price">{formatPrice(product.price_mad)}</p>
        </div>
      </Link>
      {searchId != null && <FeedbackButtons productId={product.id} searchId={searchId} />}
    </article>
  );
}
