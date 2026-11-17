import { CARD_SIZES, sized, srcSet } from "../lib/img";

// Shows the product's uploaded photo, or a plain panel until one is added in the admin panel.
// `sizes` tells the browser how wide it shows, so it downloads a fitting copy.
export default function Media({ product, index = 0, alt, sizes = CARD_SIZES, eager = false }) {
  const img = product.images?.[index];
  if (img) {
    return <img src={sized(img.url, 960)} srcSet={srcSet(img.url)} sizes={sizes} alt={alt ?? product.name}
      loading={eager ? "eager" : "lazy"} fetchPriority={eager ? "high" : undefined} decoding="async" />;
  }
  return <span className="nophoto">No photo yet</span>;
}
