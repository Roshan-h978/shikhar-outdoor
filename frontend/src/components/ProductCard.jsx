import { Link } from "react-router-dom";
import Media from "./Media";
import Price from "./Price";
import { productPath } from "../lib/format";

export default function ProductCard({ product }) {
  const sale = product.originalPrice && product.originalPrice > product.price;
  const badge = product.badge || (sale ? `-${Math.round((1 - product.price / product.originalPrice) * 100)}%` : null);
  return (
    <Link to={productPath(product)} className="card">
      <div className="card__media">
        <Media product={product} />
        {badge && <span className={`card__badge ${sale && !product.badge ? "card__badge--sale" : ""}`}>{badge}</span>}
        {product.stock <= 0 && <span className="card__out">Sold out</span>}
      </div>
      <div className="card__row">
        <span className="card__name">{product.name}</span>
        <Price price={product.price} originalPrice={product.originalPrice} />
      </div>
      <div className="card__row">
        <span className="card__meta">{product.section}</span>
        <span className="swatches" aria-label={`${product.colors.length} colours`}>
          {product.colors.map((c) => <span key={c.name} className="swatch" style={{ background: c.hex }} title={c.name} />)}
        </span>
      </div>
    </Link>
  );
}
