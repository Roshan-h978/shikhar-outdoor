// Helpers for the admin-managed categories ("For": Men, Women...) and types (Jackets...).

// Unisex pieces count for every other category too, everywhere in the shop.
export const inCategory = (product, category) =>
  product.category === category || (product.category === "Unisex" && category !== "Unisex");

export const countFor = (products, category) => products.filter((p) => inCategory(p, category)).length;

// Categories worth showing to shoppers: the ones that have products.
// Until products load, show the full list so the menu doesn't jump.
export function shopCategories(taxonomy, products, ready) {
  const names = taxonomy.categories.map((c) => c.name);
  return ready ? names.filter((n) => countFor(products, n) > 0) : names;
}

// Types with products, each with its sub-types that have products.
export function shopSections(taxonomy, products) {
  return taxonomy.sections
    .map((s) => ({
      name: s.name,
      subs: s.subSections.map((x) => x.name).filter((n) => products.some((p) => p.section === s.name && p.subSection === n)),
    }))
    .filter((s) => products.some((p) => p.section === s.name));
}

export const categoryLink = (name) => `/shop?category=${encodeURIComponent(name)}`;
