import { money } from "../lib/format";
export default function Price({ price, originalPrice }) {
  const sale = originalPrice && originalPrice > price;
  return (
    <span className="price">
      {money(price)}{sale && <s aria-label={`was ${money(originalPrice)}`}>{money(originalPrice)}</s>}
    </span>
  );
}
