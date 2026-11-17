import { Link } from "react-router-dom";
import Media from "./Media";
import Price from "./Price";
import { useCart } from "../state/cart";
import { useToast } from "../state/toast";
import { money, productPath } from "../lib/format";
import { sized, srcSet } from "../lib/img";

// Resolve a look's pieces against the live catalogue.
export function resolveLook(look, products) {
  return look.pieces
    .map((pc) => {
      const product = products.find((p) => p.id === pc.productId);
      if (!product) return null;
      const color = product.colors.find((c) => c.name === pc.color) || product.colors[0];
      return { product, color };
    })
    .filter(Boolean);
}

export default function ShopTheLook({ look, products }) {
  const { add } = useCart();
  const toast = useToast();
  const pieces = resolveLook(look, products);
  if (!pieces.length) return null;
  const inStock = pieces.filter((p) => p.product.stock > 0);
  const total = inStock.reduce((s, p) => s + p.product.price, 0);
  const addAll = () => {
    inStock.forEach(({ product, color }) => add(product, { size: product.sizes.includes("M") ? "M" : product.sizes[0], color, qty: 1 }));
    toast(`Added ${inStock.length} pieces from "${look.title}". Check sizes in your pack.`);
  };
  return (
    <article className="look">
      <div className="look__fig">
        {look.photo ? <img src={sized(look.photo, 960)} srcSet={srcSet(look.photo, 1280)} sizes="(max-width: 860px) 100vw, 45vw" alt={`Model wearing the ${look.title} look`} loading="lazy" decoding="async" /> : <Media product={pieces[0].product} alt="" />}
      </div>
      <div>
        <h3 className="look__title">{look.title}</h3>
        {look.intro && <p className="look__intro">{look.intro}</p>}
        <ul className="look__pieces">
          {pieces.map(({ product, color }) => (
            <li key={product.id} className="piece">
              <Link to={productPath(product)} className="piece__img" tabIndex={-1} aria-hidden="true"><Media product={product} alt="" sizes="96px" /></Link>
              <div className="piece__label">
                <Link to={productPath(product)}>{product.name}<small>{color.name}{product.stock <= 0 ? ", sold out" : ""}</small></Link>
              </div>
              <Price price={product.price} originalPrice={product.originalPrice} />
            </li>
          ))}
        </ul>
        <div className="look__foot">
          <div className="look__total">Full look<strong>{money(total)}</strong></div>
          <button className="btn" onClick={addAll} disabled={!inStock.length}>Add full look to pack</button>
        </div>
      </div>
    </article>
  );
}
