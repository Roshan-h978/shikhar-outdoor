// Shows the product's uploaded photo, or a plain panel until one is added in the admin panel.
export default function Media({ product, index = 0, alt }) {
  const img = product.images?.[index];
  if (img) return <img src={img.url} alt={alt ?? product.name} loading="lazy" decoding="async" />;
  return <span className="nophoto">No photo yet</span>;
}
