import { COLORS } from "../data/catalog";

const colorByName = (name) =>
  Object.values(COLORS).find((c) => c.name.toLowerCase() === name.trim().toLowerCase()) ||
  { name: name.trim(), hex: "#3A4448" };

const DEFAULT_SIZES = { Pants: ["28", "30", "32", "34", "36"], Accessories: ["One size"] };

// Shape a Django product into what the UI uses.
export function productFromApi(p) {
  const images = (p.images || [])
    .slice()
    .sort((a, b) => Number(b.is_primary) - Number(a.is_primary) || a.order - b.order)
    .map((i) => ({ id: i.id, url: i.image }));
  const colors = p.colors ? p.colors.split(",").filter(Boolean).map(colorByName) : [];
  const sizes = p.sizes
    ? p.sizes.split(",").map((s) => s.trim()).filter(Boolean)
    : DEFAULT_SIZES[p.section] || ["S", "M", "L", "XL"];
  return {
    id: p.id,
    name: p.name,
    description: p.description || "",
    features: p.features ? p.features.split("\n").filter(Boolean) : [],
    category: p.category || "Unisex",
    section: p.section || "",
    subSection: p.sub_section || "",
    badge: p.badge || null,
    price: Number(p.price),
    originalPrice: p.original_price ? Number(p.original_price) : null,
    stock: Number(p.stock) || 0,
    altitude: Number(p.altitude_rating) || 0,
    sizes,
    // The fallback is only for display: the API rejects a colour the product doesn't list.
    colors: colors.length ? colors : [{ ...COLORS.slate, fallback: true }],
    images,
  };
}

export function orderFromApi(o) {
  return {
    id: o.id,
    number: o.order_number,
    status: o.status,
    statusIndex: o.status_index ?? 0,
    subtotal: Number(o.subtotal),
    shipping: Number(o.shipping_fee || 0),
    total: Number(o.total || o.subtotal),
    createdAt: o.created_at,
    eta: o.estimated_delivery,
    payment: o.payment_method || "Cash on delivery",
    customer: {
      name: o.full_name || o.user_username || "",
      email: o.user_email || "",
      phone: o.phone || "",
      address: o.address || "",
      city: o.city || "",
      note: o.note || "",
    },
    items: (o.items || []).map((i) => ({
      productId: i.product_id, name: i.name, size: i.size, color: i.color || "", quantity: i.quantity, price: Number(i.price),
    })),
  };
}

export const messageFromApi = (m) => ({ id: m.id, fromAdmin: m.from_admin, text: m.text, createdAt: m.created_at });

export const threadFromApi = (t) => ({
  id: t.id, token: t.token, name: t.name, contact: t.contact, unread: t.unread, updatedAt: t.updated_at,
  messages: t.messages.map(messageFromApi),
});

export function userFromApi(u) {
  if (!u) return null;
  return {
    id: u.id,
    email: u.email,
    username: u.username,
    name: [u.first_name, u.last_name].filter(Boolean).join(" ") || u.username || u.email,
    firstName: u.first_name || "",
    lastName: u.last_name || "",
    joined: u.date_joined,
    isAdmin: u.role === "admin" || !!u.is_staff || !!u.is_superuser,
    mfaEnabled: !!u.mfa_enabled,
    mfaRequired: !!u.mfa_required,
    // true/false only when the server judged this very session; null when unknown.
    sessionVerified: u.session_verified ?? null,
  };
}

// UI product -> multipart form for add-product / PATCH
export function productToForm(p, files = []) {
  const f = new FormData();
  const put = (k, v) => v !== undefined && v !== null && f.append(k, v);
  put("name", p.name);
  put("description", p.description || "");
  put("category", p.category);
  put("section", p.section);
  if (p.subSection !== undefined) put("sub_section", p.subSection || "");
  put("badge", p.badge || "");
  put("price", p.price);
  put("original_price", p.originalPrice || "");
  put("stock", p.stock);
  put("altitude_rating", p.altitude || 0);
  put("sizes", (p.sizes || []).join(","));
  put("colors", (p.colors || []).map((c) => c.name).join(","));
  put("features", (p.features || []).join("\n"));
  files.forEach((file) => f.append("images", file));
  return f;
}

// Categories ("For"), types and their sub-types, as the admin set them up.
export function taxonomyFromApi(t) {
  return {
    categories: (t.categories || []).map((c) => ({ id: c.id, name: c.name, products: c.products })),
    sections: (t.sections || []).map((s) => ({
      id: s.id, name: s.name, products: s.products,
      subSections: (s.sub_sections || []).map((x) => ({ id: x.id, name: x.name, products: x.products })),
    })),
  };
}

export function blogFromApi(p) {
  return { id: p.id, title: p.title, slug: p.slug, excerpt: p.excerpt, content: p.content, cover: p.cover, published: p.published, date: p.created_at };
}
