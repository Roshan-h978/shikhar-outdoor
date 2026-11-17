import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import ProductCard from "../components/ProductCard";
import { useCatalog } from "../state/catalog";
import { BANDS } from "../data/catalog";
import { inCategory, shopCategories, shopSections } from "../lib/taxonomy";

const SORTS = {
  featured: { label: "Featured", fn: (a, b) => Number(!!b.badge) - Number(!!a.badge) },
  low: { label: "Price: low to high", fn: (a, b) => a.price - b.price },
  high: { label: "Price: high to low", fn: (a, b) => b.price - a.price },
  altitude: { label: "Warmest first", fn: (a, b) => b.altitude - a.altitude },
};

export default function Shop() {
  const { products, taxonomy, status, error, reload } = useCatalog();
  const [params, setParams] = useSearchParams();
  const category = params.get("category") || "";
  const section = params.get("section") || "";
  const sub = params.get("sub") || "";
  const band = BANDS.find((b) => b.id === params.get("band"));
  const q = params.get("q") || "";
  const sort = SORTS[params.get("sort")] ? params.get("sort") : "featured";

  const set = (key, value) => {
    const next = new URLSearchParams(params);
    if (!value || next.get(key) === value) next.delete(key); else next.set(key, value);
    if (key === "section") next.delete("sub"); // a sub-type belongs to one type
    setParams(next, { replace: true });
  };

  const categories = shopCategories(taxonomy, products, status === "ready");
  const sections = useMemo(() => shopSections(taxonomy, products), [taxonomy, products]);
  const subs = sections.find((s) => s.name === section)?.subs || [];
  const list = useMemo(() => {
    const term = q.toLowerCase();
    return products
      .filter((p) => !category || inCategory(p, category))
      .filter((p) => !section || p.section === section)
      .filter((p) => !sub || p.subSection === sub)
      .filter((p) => !band || band.id === "valley" || p.altitude >= band.min)
      .filter((p) => !term || `${p.name} ${p.section} ${p.subSection} ${p.description}`.toLowerCase().includes(term))
      .sort(SORTS[sort].fn);
  }, [products, category, section, sub, band, q, sort]);

  const title = q ? `“${q}”` : sub || category || section || "Shop";
  const filtered = category || section || band || q;
  const failed = status === "error" && !products.length;
  // A new key replays the cards' entrance whenever the filters change.
  const gridKey = [category, section, sub, band?.id, q, sort].join("|");

  return (
    <div className="page">
      <div className="wrap">
        <h1 className="shop__title" key={title}>{title}</h1>
        {!failed && <p className="count">{list.length} {list.length === 1 ? "piece" : "pieces"}{band ? `, rated for ${band.min.toLocaleString("en-IN")} m and above` : ""}</p>}

        <div className="filterbar">
          <div className="chips" role="group" aria-label="Filter">
            <button className="chip" aria-pressed={!filtered} onClick={() => setParams({}, { replace: true })}>All</button>
            {categories.map((c) => <button key={c} className="chip" aria-pressed={category === c} onClick={() => set("category", c)}>{c}</button>)}
            {sections.length > 0 && <span className="chips__sep" aria-hidden="true" />}
            {sections.map((s) => <button key={s.name} className="chip" aria-pressed={section === s.name} onClick={() => set("section", s.name)}>{s.name}</button>)}
          </div>
          <label className="sort">
            <span className="sr-only">Sort</span>
            <select className="select" value={sort} onChange={(e) => set("sort", e.target.value === "featured" ? "" : e.target.value)}>
              {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
          </label>
        </div>
        {subs.length > 0 && (
          <div className="chips chips--sub" role="group" aria-label={`${section} types`}>
            {subs.map((s) => <button key={s} className="chip chip--sm" aria-pressed={sub === s} onClick={() => set("sub", s)}>{s}</button>)}
          </div>
        )}

        {status === "loading" ? (
          <div className="grid">{Array.from({ length: 8 }, (_, i) => <div key={i} className="skeleton" style={{ aspectRatio: "4/5" }} />)}</div>
        ) : failed ? (
          <div className="empty" role="alert">
            <strong>We couldn't load the shop</strong>
            <span>{error}</span>
            <button className="btn" onClick={reload}>Try again</button>
          </div>
        ) : list.length ? (
          <div className="grid grid--enter" key={gridKey}>
            {list.map((p, i) => <div key={p.id} style={{ "--i": Math.min(i, 11) }}><ProductCard product={p} /></div>)}
          </div>
        ) : (
          <div className="empty">
            <strong>Nothing matches</strong>
            <span>Try another filter or a broader search.</span>
            <button className="btn btn--ghost" onClick={() => setParams({}, { replace: true })}>Show everything</button>
          </div>
        )}
      </div>
    </div>
  );
}
