import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";
import ProductCard from "../components/ProductCard";
import { useCatalog } from "../state/catalog";
import { BANDS, CATEGORIES } from "../data/catalog";

const SORTS = {
  featured: { label: "Featured", fn: (a, b) => Number(!!b.badge) - Number(!!a.badge) },
  low: { label: "Price: low to high", fn: (a, b) => a.price - b.price },
  high: { label: "Price: high to low", fn: (a, b) => b.price - a.price },
  altitude: { label: "Warmest first", fn: (a, b) => b.altitude - a.altitude },
};

export default function Shop() {
  const { products, status, error, reload } = useCatalog();
  const [params, setParams] = useSearchParams();
  const category = params.get("category") || "";
  const section = params.get("section") || "";
  const band = BANDS.find((b) => b.id === params.get("band"));
  const q = params.get("q") || "";
  const sort = SORTS[params.get("sort")] ? params.get("sort") : "featured";

  const set = (key, value) => {
    const next = new URLSearchParams(params);
    if (!value || next.get(key) === value) next.delete(key); else next.set(key, value);
    setParams(next, { replace: true });
  };

  const sections = useMemo(() => [...new Set(products.map((p) => p.section).filter(Boolean))], [products]);
  const list = useMemo(() => {
    const term = q.toLowerCase();
    return products
      .filter((p) => !category || p.category === category || (p.category === "Unisex" && category !== "Unisex"))
      .filter((p) => !section || p.section === section)
      .filter((p) => !band || band.id === "valley" || p.altitude >= band.min)
      .filter((p) => !term || `${p.name} ${p.section} ${p.description}`.toLowerCase().includes(term))
      .sort(SORTS[sort].fn);
  }, [products, category, section, band, q, sort]);

  const title = q ? `“${q}”` : category || section || "Shop";
  const filtered = category || section || band || q;
  const failed = status === "error" && !products.length;

  return (
    <div className="page">
      <div className="wrap">
        <h1>{title}</h1>
        {!failed && <p className="count">{list.length} {list.length === 1 ? "piece" : "pieces"}{band ? `, rated for ${band.min.toLocaleString("en-IN")} m and above` : ""}</p>}

        <div className="filterbar">
          <div className="chips" role="group" aria-label="Filter">
            <button className="chip" aria-pressed={!filtered} onClick={() => setParams({}, { replace: true })}>All</button>
            {CATEGORIES.map((c) => <button key={c} className="chip" aria-pressed={category === c} onClick={() => set("category", c)}>{c}</button>)}
            <span className="chips__sep" aria-hidden="true" />
            {sections.map((s) => <button key={s} className="chip" aria-pressed={section === s} onClick={() => set("section", s)}>{s}</button>)}
          </div>
          <label className="sort">
            <span className="sr-only">Sort</span>
            <select className="select" value={sort} onChange={(e) => set("sort", e.target.value === "featured" ? "" : e.target.value)}>
              {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
          </label>
        </div>

        {status === "loading" ? (
          <div className="grid">{Array.from({ length: 8 }, (_, i) => <div key={i} className="skeleton" style={{ aspectRatio: "4/5" }} />)}</div>
        ) : failed ? (
          <div className="empty" role="alert">
            <strong>We couldn't load the shop</strong>
            <span>{error}</span>
            <button className="btn" onClick={reload}>Try again</button>
          </div>
        ) : list.length ? (
          <div className="grid">{list.map((p) => <ProductCard key={p.id} product={p} />)}</div>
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
