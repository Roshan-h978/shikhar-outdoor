import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Close, Search } from "./Icons";
import Media from "./Media";
import Price from "./Price";
import { productPath } from "../lib/format";
import { categoryLink, shopCategories } from "../lib/taxonomy";
import { useCatalog } from "../state/catalog";
import "../styles/search.css";

const MAX_HITS = 6;

export default function SearchPanel({ onClose }) {
  const { products, taxonomy, status } = useCatalog();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef(null);
  const navigate = useNavigate();

  useEffect(() => { input.current?.focus(); }, []);
  useEffect(() => {
    const esc = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onClose]);

  const term = q.trim().toLowerCase();
  const matches = useMemo(
    () => (term ? products.filter((p) => `${p.name} ${p.section} ${p.category} ${p.description}`.toLowerCase().includes(term)) : []),
    [products, term]
  );
  const hits = matches.slice(0, MAX_HITS);
  const sections = useMemo(() => [...new Set(products.map((p) => p.section).filter(Boolean))], [products]);

  const open = (path) => { navigate(path); onClose(); };
  const seeAll = () => open(`/shop?q=${encodeURIComponent(q.trim())}`);
  const onKey = (e) => {
    if (!hits.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => (i + 1) % hits.length); }
    if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => (i - 1 + hits.length) % hits.length); }
  };
  const submit = (e) => {
    e.preventDefault();
    if (hits[active]) open(productPath(hits[active]));
    else if (term) seeAll();
  };

  return (
    <div className="sp" role="dialog" aria-modal="true" aria-label="Search products">
      <div className="sp__scrim" onClick={onClose} />
      <div className="sp__panel">
        <form className="sp__bar" onSubmit={submit}>
          <Search />
          <input ref={input} value={q} onChange={(e) => { setQ(e.target.value); setActive(0); }} onKeyDown={onKey} placeholder="Search jackets, fleece, pants…" aria-label="Search products" autoComplete="off" />
          {q && <button type="button" className="sp__clear" onClick={() => { setQ(""); input.current?.focus(); }} aria-label="Clear search"><Close /></button>}
          <button type="button" className="sp__esc" onClick={onClose}>Esc</button>
        </form>

        <div className="sp__body">
          {!term && (
            <>
              <p className="sp__label">Shop by</p>
              <div className="sp__chips">
                {shopCategories(taxonomy, products, status === "ready").map((c) => <Link key={c} to={categoryLink(c)} onClick={onClose}>{c}</Link>)}
                {sections.map((s) => <Link key={s} to={`/shop?section=${encodeURIComponent(s)}`} onClick={onClose}>{s}</Link>)}
              </div>
            </>
          )}

          {term && hits.length === 0 && (
            <div className="sp__none"><b>No results for “{q.trim()}”</b><span>Check the spelling, or browse the <Link className="link" to="/shop" onClick={onClose}>whole shop</Link>.</span></div>
          )}

          {hits.length > 0 && (
            <>
              <p className="sp__label">{matches.length} {matches.length === 1 ? "result" : "results"}</p>
              <div className="sp__hits">
                {hits.map((p, i) => (
                  <Link key={p.id} to={productPath(p)} className={`sp__hit ${i === active ? "is-active" : ""}`} onClick={onClose} onMouseEnter={() => setActive(i)}>
                    <span className="sp__img"><Media product={p} alt="" /></span>
                    <span className="sp__name"><b>{p.name}</b><small>{p.category}, {p.section}</small></span>
                    <Price price={p.price} originalPrice={p.originalPrice} />
                  </Link>
                ))}
              </div>
              {matches.length > MAX_HITS && <button type="button" className="sp__all" onClick={seeAll}>See all {matches.length} results</button>}
            </>
          )}
        </div>

        <div className="sp__foot"><span><kbd>↑</kbd><kbd>↓</kbd> to move</span><span><kbd>Enter</kbd> to open</span><span><kbd>Esc</kbd> to close</span></div>
      </div>
    </div>
  );
}
