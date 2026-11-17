import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import Media from "../components/Media";
import { sized } from "../lib/img";
import Price from "../components/Price";
import ProductCard from "../components/ProductCard";
import { useCatalog } from "../state/catalog";
import { useCart } from "../state/cart";
import { useWishlist } from "../state/wishlist";
import { useAuth } from "../state/auth";
import { useToast } from "../state/toast";
import { api } from "../api";
import { FREE_SHIPPING_OVER, MAX_PER_PRODUCT, bandFor } from "../data/catalog";
import { splitFeature } from "../lib/features";
import { money } from "../lib/format";

const Chevron = () => <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M6 9l6 6 6-6" /></svg>;

function Stock({ n }) {
  if (n <= 0) return <span className="stock stock--out">Sold out</span>;
  if (n <= 5) return <span className="stock stock--low">Only {n} left</span>;
  return <span className="stock">In stock, ships from Kathmandu in 1–2 days</span>;
}

function Reviews({ productId }) {
  const { user } = useAuth();
  const toast = useToast();
  const [list, setList] = useState([]);
  const [rating, setRating] = useState(5);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");
  const current = useRef(productId);
  current.current = productId;
  const latest = useRef(0);
  // Always loads the product on screen, and only the newest answer is kept.
  const load = () => {
    const n = ++latest.current;
    const keep = (rows) => { if (n === latest.current) setList(rows); };
    return api.reviews(current.current).then(keep).catch(() => keep([]));
  };
  useEffect(() => { setList([]); setText(""); setRating(5); setFormError(""); load(); }, [productId]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async (e) => {
    e.preventDefault();
    if (text.trim().length < 10) return toast("Write at least a sentence about how it performed.", "err");
    setBusy(true); setFormError("");
    try {
      await api.addReview(productId, { rating, text: text.trim() });
      setText(""); toast("Review posted. Thank you."); load();
    } catch (err) {
      setFormError(err.code === "purchase_required" ? "You can write a trail report once this product has been delivered to you." : err.message);
    } finally { setBusy(false); }
  };
  const avg = list.length ? list.reduce((s, r) => s + r.rating, 0) / list.length : 0;

  return (
    <section className="sec" aria-labelledby="rev">
      <div className="sec__head">
        <h2 id="rev">Trail reports</h2>
        {list.length > 0 && <span><span className="stars">{"★".repeat(Math.round(avg))}</span> {avg.toFixed(1)} from {list.length}</span>}
      </div>
      <div className="two">
        <div className="reviews">
          {list.length === 0 && <p className="muted">No reports yet. If you have worn this on a trek, tell others how it did.</p>}
          {list.map((r) => (
            <div className="review" key={r.id}>
              <div className="stars" aria-label={`${r.rating} out of 5`}>{"★".repeat(r.rating)}{"☆".repeat(5 - r.rating)}</div>
              <p style={{ margin: "6px 0" }}>{r.text}</p>
              <small className="muted">{r.author}, {r.date}</small>
            </div>
          ))}
        </div>
        <div className="box">
          {user ? (
            <form onSubmit={submit}>
              <h2>Write a trail report</h2>
              <div className="field"><span>Rating</span>
                <div className="starpick" role="group" aria-label="Rating">
                  {[1, 2, 3, 4, 5].map((n) => <button type="button" key={n} aria-pressed={n <= rating} onClick={() => setRating(n)} aria-label={`${n} stars`}>★</button>)}
                </div>
              </div>
              <label className="field"><span>Where did you wear it and how did it do?</span>
                <textarea className="textarea" value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} />
              </label>
              {formError && <p className="err" role="alert">{formError}</p>}
              <button className="btn" disabled={busy}>{busy ? "Posting…" : "Post report"}</button>
            </form>
          ) : (
            <p style={{ margin: 0 }}><Link className="link" to="/login">Sign in</Link> to write a trail report.</p>
          )}
        </div>
      </div>
    </section>
  );
}

export default function Product() {
  const { id } = useParams();
  const { products, status } = useCatalog();
  const { add } = useCart();
  const { has, toggle } = useWishlist();
  const toast = useToast();
  const [product, setProduct] = useState(null);
  const [missing, setMissing] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [color, setColor] = useState(null);
  const [size, setSize] = useState("");
  const [qty, setQty] = useState(1);
  const [view, setView] = useState(0);

  useEffect(() => {
    setMissing(false); setLoadError("");
    if (!/^\d+$/.test(id)) { setProduct(null); setMissing(true); return; }
    const cached = products.find((p) => String(p.id) === id);
    if (cached) { setProduct(cached); return; }
    setProduct((p) => (String(p?.id) === id ? p : null));
    if (status === "loading") return;
    let stale = false;
    api.product(id)
      .then((p) => { if (!stale) setProduct(p); })
      .catch((e) => { if (stale) return; if (e.status === 404) setMissing(true); else setLoadError(e.message); });
    return () => { stale = true; };
  }, [id, products, status, attempt]);

  useEffect(() => {
    if (!product) return;
    setColor(product.colors[0]); setSize(product.sizes.length === 1 ? product.sizes[0] : ""); setQty(1); setView(0);
    document.title = `${product.name} — Shikhar Outdoor`;
    window.scrollTo(0, 0);
    return () => { document.title = "Shikhar Outdoor — Trekking clothing made in Nepal"; };
  }, [product]);

  const related = useMemo(
    () => product ? products.filter((p) => p.id !== product.id && p.stock > 0 && (p.section === product.section || p.category === product.category)).slice(0, 4) : [],
    [products, product]
  );

  if (missing) return <div className="wrap center"><h1 className="display">We couldn't find that product</h1><Link to="/shop" className="btn">Back to the shop</Link></div>;
  if (loadError) return <div className="wrap center"><h1 className="display">We couldn't load that product</h1><p className="muted" role="alert">{loadError}</p><button className="btn" onClick={() => setAttempt((n) => n + 1)}>Try again</button></div>;
  if (!product || String(product.id) !== id || !color) return <div className="wrap page"><div className="skeleton" style={{ height: "70vh" }} /></div>;

  const out = product.stock <= 0;
  const fav = has(product.id);
  const thumbs = product.images.map((i) => i.url);
  const maxQty = Math.min(MAX_PER_PRODUCT, product.stock);
  const onAdd = () => {
    if (!size) return toast("Choose a size first.", "err");
    add(product, { size, color, qty });
  };

  return (
    <div className="page">
      <div className="wrap">
        <nav className="crumbs" aria-label="Breadcrumb">
          <Link to="/shop">Shop</Link><span>/</span>
          <Link to={`/shop?section=${encodeURIComponent(product.section)}`}>{product.section}</Link><span>/</span>
          <span aria-current="page">{product.name}</span>
        </nav>
        <div className="pdp">
          <div className="pdp__info">
            <p className="pdp__tag">{product.badge || product.section}</p>
            <h1>{product.name}</h1>
            <div className="pdp__price"><Price price={product.price} originalPrice={product.originalPrice} /></div>
            <p>{product.description}</p>
          </div>

          <div className="pdp__media">
            <div className="pdp__main">
              <Media product={product} index={view} sizes="(max-width: 860px) 100vw, 40vw" eager={view === 0} />
            </div>
            {thumbs.length > 1 && (
              <div className="pdp__thumbs">
                {thumbs.map((src, i) => <button key={src} className="thumb" aria-pressed={i === view} onClick={() => setView(i)} aria-label={`View ${i + 1}`}><img src={sized(src, 320)} alt="" loading="lazy" decoding="async" /></button>)}
              </div>
            )}
            <p className="pdp__made"><b>Made in Nepal</b> Sent from Kathmandu in 1–2 days</p>
          </div>

          <div className="pdp__buy">
            <div className="pdp__block">
              <div className="pdp__label">Size</div>
              <div className="sizes" role="group" aria-label="Size">
                {product.sizes.map((s) => <button key={s} className="size" aria-pressed={s === size} onClick={() => setSize(s)} disabled={out}>{s}</button>)}
              </div>
              <Link to="/help/sizing" className="link pdp__guide">Size guide</Link>
            </div>

            <div className="pdp__block">
              <div className="pdp__label">Colour <span>{color.name}</span></div>
              <div className="colors" role="group" aria-label="Colour">
                {product.colors.map((c) => (
                  <button key={c.name} className="colorbtn" style={{ background: c.hex }} aria-pressed={c.name === color.name} aria-label={c.name} title={c.name} onClick={() => setColor(c)} />
                ))}
              </div>
            </div>

            <div className="pdp__block">
              <Stock n={product.stock} />
              <div className="qty" aria-label="Quantity">
                <button onClick={() => setQty((q) => Math.max(1, q - 1))} disabled={qty <= 1 || out} aria-label="One fewer">−</button>
                <span>{qty}</span>
                <button onClick={() => setQty((q) => Math.min(maxQty, q + 1))} disabled={out || qty >= maxQty} aria-label="One more">+</button>
              </div>
              <div className="buy">
                <button className="btn btn--ghost" aria-pressed={fav} onClick={() => { toggle(product.id); toast(fav ? "Removed from favourites." : "Saved to favourites."); }}>{fav ? "Saved" : "Favourite"}</button>
                <button className="btn" onClick={onAdd} disabled={out}>{out ? "Sold out" : "Add to pack"}</button>
              </div>
            </div>
          </div>

          <div className="pdp__accs">
            {product.features.length > 0 && (
              <details className="acc">
                <summary>Materials and details<Chevron /></summary>
                <ul className="acc__body acc__list">{product.features.map((f) => { const x = splitFeature(f); return <li key={f}>{x.text ? <><b>{x.title}</b> {x.text}</> : x.title}</li>; })}</ul>
              </details>
            )}
            {product.altitude > 0 && (
              <details className="acc">
                <summary>Altitude rating<Chevron /></summary>
                <p className="acc__body">Rated to {product.altitude.toLocaleString("en-IN")} m, the {bandFor(product.altitude).name.toLowerCase()} band. {bandFor(product.altitude).hint}.</p>
              </details>
            )}
            <details className="acc">
              <summary>Delivery and exchange<Chevron /></summary>
              <p className="acc__body">Dispatched from Kathmandu in 1–2 days. Free delivery inside Nepal over {money(FREE_SHIPPING_OVER)}, cash on delivery, and a 7-day size exchange.</p>
            </details>
          </div>
        </div>

        {related.length > 0 && (
          <section className="sec">
            <div className="sec__head sec__head--center"><h2>You might also like</h2></div>
            <div className="grid">{related.map((p) => <ProductCard key={p.id} product={p} />)}</div>
          </section>
        )}

        <Reviews productId={product.id} />
      </div>
    </div>
  );
}
