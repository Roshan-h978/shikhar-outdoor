import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { FREE_SHIPPING_OVER, MAX_PER_PRODUCT, SHIPPING_FEE } from "../data/catalog";
import { useCatalog } from "./catalog";
import { useToast } from "./toast";

const KEY = "so_cart_v1";
const Ctx = createContext(null);
export const useCart = () => useContext(Ctx);

// Only real image URLs go in a saved cart line; inline data: URLs would bloat storage.
const lineImage = (url) => (url && !url.startsWith("data:") ? url : null);

const read = () => {
  try {
    const lines = JSON.parse(localStorage.getItem(KEY));
    return Array.isArray(lines) ? lines.map((l) => ({ ...l, image: lineImage(l.image) })) : [];
  } catch { return []; }
};

const names = (lines) => lines.map((l) => l.name).join(", ");

// The server's limit covers a product across every size and colour, not each line.
const unitsOf = (lines, productId) => lines.reduce((n, l) => (l.productId === productId ? n + l.qty : n), 0);
const roomFor = (lines, line) => (line.max || MAX_PER_PRODUCT) - unitsOf(lines, line.productId);

export function CartProvider({ children }) {
  const [items, setItems] = useState(read);
  const [open, setOpen] = useState(false);
  const { products, status } = useCatalog();
  const toast = useToast();
  const latest = useRef(items);
  latest.current = items;

  useEffect(() => {
    try {
      const json = JSON.stringify(items);
      if (localStorage.getItem(KEY) !== json) localStorage.setItem(KEY, json);
    } catch { /* noop */ }
  }, [items]);

  useEffect(() => {
    const sync = (e) => {
      if (e.key === KEY || e.key === null) setItems(read()); // null: storage was cleared
    };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);

  // A saved pack can outlive what it holds: products get removed and prices change.
  useEffect(() => {
    if (status !== "ready") return;
    const byId = new Map(products.map((p) => [String(p.id), p]));
    const gone = latest.current.filter((i) => !byId.has(String(i.productId)));
    const kept = latest.current.filter((i) => byId.has(String(i.productId)));
    const repriced = kept.filter((i) => byId.get(String(i.productId)).price !== i.price);
    // Packs saved before the fallback was marked would send it to the API as a real colour.
    const fallbackOf = (i) => byId.get(String(i.productId)).colors.find((c) => c.fallback);
    const unmarked = kept.filter((i) => fallbackOf(i) && !i.color?.fallback);
    if (!gone.length && !repriced.length && !unmarked.length) return;
    setItems(kept.map((i) => ({ ...i, price: byId.get(String(i.productId)).price, color: fallbackOf(i) || i.color })));
    if (gone.length) toast(`Removed from your pack, no longer available: ${names(gone)}.`, "err");
    if (repriced.length) toast(`Price changed in your pack: ${names(repriced)}.`);
  }, [products, status, toast]);

  const add = useCallback((product, { size, color, qty = 1 }) => {
    if (!product.sizes?.includes(size)) { toast(`${product.name} isn't available in that size.`, "err"); return; }
    const key = `${product.id}|${size}|${color?.name || ""}`;
    const max = Math.max(1, Math.min(MAX_PER_PRODUCT, product.stock));
    const room = max - unitsOf(latest.current, product.id);
    if (room < qty) toast(`You can have up to ${max} of ${product.name} in your pack, across all sizes and colours.`, "err");
    setItems((s) => {
      const n = Math.min(qty, max - unitsOf(s, product.id));
      if (n <= 0) return s;
      const hit = s.find((i) => i.key === key);
      if (hit) return s.map((i) => (i.key === key ? { ...i, qty: i.qty + n, max } : i));
      return [...s, {
        key, productId: product.id, name: product.name, price: product.price, size, qty: n,
        color, image: lineImage(product.images?.[0]?.url), max,
      }];
    });
    setOpen(true);
  }, [toast]);
  const setQty = useCallback((key, qty) => setItems((s) => s.map((i) => (i.key === key ? { ...i, qty: Math.max(1, Math.min(i.qty + roomFor(s, i), qty)) } : i))), []);
  const canAddTo = useCallback((line) => roomFor(items, line) > 0, [items]);
  const remove = useCallback((key) => setItems((s) => s.filter((i) => i.key !== key)), []);
  const clear = useCallback(() => setItems([]), []);

  const totals = useMemo(() => {
    const subtotal = items.reduce((s, i) => s + i.price * i.qty, 0);
    const shipping = subtotal === 0 || subtotal >= FREE_SHIPPING_OVER ? 0 : SHIPPING_FEE;
    return { count: items.reduce((s, i) => s + i.qty, 0), subtotal, shipping, total: subtotal + shipping, toFree: Math.max(0, FREE_SHIPPING_OVER - subtotal) };
  }, [items]);

  return <Ctx.Provider value={{ items, add, setQty, remove, clear, canAddTo, open, setOpen, ...totals }}>{children}</Ctx.Provider>;
}
