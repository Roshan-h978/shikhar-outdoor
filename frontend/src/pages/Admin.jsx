import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../state/auth";
import { useCatalog } from "../state/catalog";
import { useToast } from "../state/toast";
import { api, STAGES } from "../api";
import AdminActivity from "../components/AdminActivity";
import AdminSecurity from "../components/AdminSecurity";
import AdminCategories from "../components/AdminCategories";
import AdminBlog from "../components/AdminBlog";
import AdminMessages from "../components/AdminMessages";
import { Logo } from "../components/Logo";
import Media from "../components/Media";
import { AuthUnavailable, PageSkeleton } from "../components/PageState";
import { resolveLook } from "../components/ShopTheLook";
import { COLORS } from "../data/catalog";
import { money, date } from "../lib/format";
import { sized } from "../lib/img";
import "../styles/admin.css";

const MAX_PHOTO = 5 * 1024 * 1024;
const isOpen = (o) => o.status !== "Delivered" && o.status !== "Cancelled";
const MAX_HERO = 8;
const DAY = 86400000;
const MESSAGE_CHECK = 10000; // new customer messages show up within this many ms
const sold = (o) => o.status !== "Cancelled";

const Icon = ({ d }) => <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
const TABS = [
  ["Overview", "M4 13h6V4H4zM14 20h6v-9h-6zM14 8h6V4h-6zM4 20h6v-3H4z"],
  ["Hero images", "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M9 9h.01"],
  ["Products", "M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8"],
  ["Categories", "M4 5h7v7H4zM13 5h7v7h-7zM4 14h7v6H4zM13 17h7M16.5 14v6"],
  ["Orders", "M6 3h12l2 5v12H4V8zM4 8h16M9 12h6"],
  ["Messages", "M4 5h16v11H9l-5 4z"],
  ["Looks", "M9 3 4 6l2 4 2-1v11h8V9l2 1 2-4-5-3a3 3 0 0 1-6 0z"],
  ["Blog", "M5 4h11l3 3v13H5zM9 9h6M9 13h6M9 17h4"],
  ["Customers", "M16 19c0-2.8-1.8-5-4-5s-4 2.2-4 5M12 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6M20 18c0-2-1-3.6-2.5-4.4M16.5 5.4a3 3 0 0 1 0 5.2"],
  ["Activity", "M4 12h4l3-8 4 16 3-8h2"],
  ["Security", "M12 3 4 6v6c0 4.5 3.4 8.3 8 9 4.6-.7 8-4.5 8-9V6zM9 12l2 2 4-4"],
];

// Daily sales for the last two weeks. One series, so the title names it and no legend is needed.
function SalesChart({ orders }) {
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const days = Array.from({ length: 14 }, (_, i) => {
    const start = today.getTime() - (13 - i) * DAY;
    const rows = orders.filter((o) => { const t = new Date(o.createdAt).getTime(); return sold(o) && t >= start && t < start + DAY; });
    return { start, total: rows.reduce((s, o) => s + o.total, 0), count: rows.length };
  });
  const top = Math.max(...days.map((d) => d.total), 1);
  const label = (t) => new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  return (
    <figure className="chart" aria-label={`Sales for the last 14 days, ${money(days.reduce((s, d) => s + d.total, 0))} in total`}>
      <div className="chart__plot">
        <span className="chart__max">{money(top)}</span>
        {days.map((d) => (
          <div key={d.start} className="chart__col" tabIndex={0}>
            <i style={{ height: `${(d.total / top) * 100}%` }} />
            <span className="chart__tip"><b>{money(d.total)}</b>{label(d.start)}, {d.count} {d.count === 1 ? "order" : "orders"}</span>
          </div>
        ))}
      </div>
      <figcaption className="chart__axis"><span>{label(days[0].start)}</span><span>Today</span></figcaption>
    </figure>
  );
}
const EMPTY = { name: "", description: "", category: "", section: "", subSection: "", badge: "", price: "", originalPrice: "", stock: "10", altitude: "3000", sizes: "S, M, L, XL", colors: ["Slate"], features: "" };

function stockPill(n) {
  if (n <= 0) return <span className="pill pill--bad">Sold out</span>;
  if (n <= 5) return <span className="pill pill--warn">{n} left</span>;
  return <span className="pill pill--ok">{n}</span>;
}

function HeroEditor() {
  const toast = useToast();
  const [images, setImages] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.heroImages().then(setImages).catch((x) => { setImages([]); toast(x.message, "err"); }); }, [toast]);

  const add = async (files) => {
    const tooBig = files.find((f) => f.size > MAX_PHOTO);
    if (tooBig) return toast(`${tooBig.name} is over 5 MB. Use a smaller photo.`, "err");
    setBusy(true);
    try { setImages(await api.addHeroImages(files)); toast(files.length > 1 ? "Pictures added." : "Picture added."); }
    catch (x) { toast(x.message, "err"); } finally { setBusy(false); }
  };
  const remove = async (id) => {
    if (!window.confirm("Remove this picture from the home page?")) return;
    try { setImages(await api.deleteHeroImage(id)); toast("Picture removed."); } catch (x) { toast(x.message, "err"); }
  };

  if (!images) return <div className="skeleton dash__loading" />;
  return (
    <>
      <div className="toolbar">
        <span className="muted">{images.length} of {MAX_HERO} pictures. They slide in this order on the home page.</span>
        <label className="btn">
          {busy ? "Uploading…" : "Add pictures"}
          <input type="file" multiple className="sr-only" accept="image/jpeg,image/png,image/webp" disabled={busy || images.length >= MAX_HERO} onChange={(e) => { const f = [...e.target.files]; e.target.value = ""; if (f.length) add(f); }} />
        </label>
      </div>
      {images.length === 0 ? <div className="dash__empty">No pictures yet. Add a wide JPG, PNG or WebP, up to 5 MB each.</div> : (
        <div className="herogrid">
          {images.map((img, i) => (
            <figure key={img.id}>
              <img src={sized(img.url, 640)} alt={`Picture ${i + 1}`} loading="lazy" />
              <figcaption><span>{i + 1}</span><button onClick={() => remove(img.id)}>Remove</button></figcaption>
            </figure>
          ))}
        </div>
      )}
    </>
  );
}

function ProductEditor({ product, onClose, onSaved, taxonomy, goToCategories }) {
  const toast = useToast();
  const [f, setF] = useState(() => product ? {
    name: product.name, description: product.description, category: product.category, section: product.section,
    subSection: product.subSection || "", badge: product.badge || "", price: String(product.price), originalPrice: product.originalPrice ? String(product.originalPrice) : "",
    stock: String(product.stock), altitude: String(product.altitude || ""), sizes: product.sizes.join(", "),
    colors: product.colors.map((c) => c.name), features: (product.features || []).join("\n"),
  } : { ...EMPTY, category: taxonomy.categories[0]?.name || "", section: taxonomy.sections[0]?.name || "" });
  const subOptions = taxonomy.sections.find((s) => s.name === f.section)?.subSections || [];
  const [files, setFiles] = useState([]);
  const [images, setImages] = useState(product?.images || []);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }));

  const save = async (e) => {
    e.preventDefault(); setErr("");
    const price = Number(f.price), stock = parseInt(f.stock, 10), orig = f.originalPrice ? Number(f.originalPrice) : null;
    if (f.name.trim().length < 3) return setErr("Give the product a name of at least 3 characters.");
    if (!(price > 0)) return setErr("Enter a price above zero.");
    if (orig !== null && orig <= price) return setErr("The original price must be higher than the selling price, or leave it empty.");
    if (!(stock >= 0)) return setErr("Enter the stock as a whole number.");
    const sizes = f.sizes.split(",").map((s) => s.trim()).filter(Boolean);
    if (!sizes.length) return setErr("Add at least one size.");
    if (!f.category || !f.section) return setErr("Choose who it's for and its type. Add them under Categories if the list is empty.");
    const tooBig = files.find((x) => x.size > MAX_PHOTO);
    if (tooBig) return setErr(`${tooBig.name} is over 5 MB. Use a smaller photo.`);
    const data = {
      name: f.name.trim(), description: f.description.trim(), category: f.category, section: f.section, subSection: f.subSection,
      badge: f.badge.trim() || null, price, originalPrice: orig, stock, altitude: parseInt(f.altitude, 10) || 0, sizes,
      colors: f.colors.map((n) => Object.values(COLORS).find((c) => c.name === n)).filter(Boolean),
      features: f.features.split("\n").map((s) => s.trim()).filter(Boolean),
    };
    if (!data.colors.length) data.colors = [COLORS.slate];
    setBusy(true);
    try {
      if (product) await api.updateProduct(product.id, data, files); else await api.createProduct(data, files);
      toast(product ? "Product saved." : "Product added.");
      onSaved();
    } catch (x) { setErr(x.message); } finally { setBusy(false); }
  };

  const removeImage = async (img) => {
    try { await api.deleteImage(product.id, img.id); setImages((s) => s.filter((i) => i.id !== img.id)); toast("Photo removed."); onSaved(true); }
    catch (x) { toast(x.message, "err"); }
  };

  return (
    <div className="modal" role="dialog" aria-modal="true" aria-label={product ? "Edit product" : "Add product"} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <form className="modal__box" onSubmit={save} noValidate>
        <h2>{product ? `Edit ${product.name}` : "Add a product"}</h2>
        <label className="field"><span>Name</span><input className="input" value={f.name} onChange={set("name")} /></label>
        <label className="field"><span>Description</span><textarea className="textarea" value={f.description} onChange={set("description")} /></label>
        <div className="row2">
          <label className="field"><span>For</span>
            <select className="select" value={f.category} onChange={set("category")}>
              {!taxonomy.categories.some((c) => c.name === f.category) && <option value="">Choose…</option>}
              {taxonomy.categories.map((c) => <option key={c.id}>{c.name}</option>)}
            </select>
          </label>
          <label className="field"><span>Type</span>
            <select className="select" value={f.section} onChange={(e) => setF((s) => ({ ...s, section: e.target.value, subSection: "" }))}>
              {!taxonomy.sections.some((s) => s.name === f.section) && <option value="">Choose…</option>}
              {taxonomy.sections.map((s) => <option key={s.id}>{s.name}</option>)}
            </select>
          </label>
          <label className="field"><span>Sub-type (optional)</span>
            <select className="select" value={f.subSection} onChange={set("subSection")} disabled={!subOptions.length}>
              <option value="">{subOptions.length ? "None" : "No sub-types for this type"}</option>
              {subOptions.map((s) => <option key={s.id}>{s.name}</option>)}
            </select>
          </label>
          <div className="field"><span>&nbsp;</span><button type="button" className="link" style={{ justifySelf: "start", alignSelf: "center" }} onClick={goToCategories}>Manage categories</button></div>
          <label className="field"><span>Price (Rs)</span><input className="input" inputMode="numeric" value={f.price} onChange={set("price")} /></label>
          <label className="field"><span>Original price, if on sale</span><input className="input" inputMode="numeric" value={f.originalPrice} onChange={set("originalPrice")} /></label>
          <label className="field"><span>Stock</span><input className="input" inputMode="numeric" value={f.stock} onChange={set("stock")} /></label>
          <label className="field"><span>Rated altitude (m)</span><input className="input" inputMode="numeric" value={f.altitude} onChange={set("altitude")} /></label>
          <label className="field"><span>Badge</span><input className="input" value={f.badge} onChange={set("badge")} placeholder="New, Bestseller" /></label>
          <label className="field"><span>Sizes, separated by commas</span><input className="input" value={f.sizes} onChange={set("sizes")} /></label>
        </div>
        <div className="field"><span>Colours</span>
          <div className="checks">
            {Object.values(COLORS).map((c) => (
              <label key={c.name}>
                <input type="checkbox" checked={f.colors.includes(c.name)} onChange={(e) => setF((s) => ({ ...s, colors: e.target.checked ? [...s.colors, c.name] : s.colors.filter((n) => n !== c.name) }))} />
                <span className="swatch" style={{ background: c.hex }} /> {c.name}
              </label>
            ))}
          </div>
        </div>
        <label className="field"><span>Details, one per line</span><textarea className="textarea" value={f.features} onChange={set("features")} /></label>
        <div className="field"><span>Photos</span>
          {images.length > 0 && <div className="imgs">{images.map((i) => <figure key={i.id}><img src={sized(i.url, 320)} alt="" loading="lazy" /><button type="button" onClick={() => removeImage(i)} aria-label="Remove photo">×</button></figure>)}</div>}
          <input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(e) => setFiles([...e.target.files])} />
          <small>JPG, PNG or WebP up to 5 MB. The first photo becomes the main image.</small>
        </div>
        {err && <p className="err" role="alert">{err}</p>}
        <div className="modal__foot">
          <button type="button" className="btn btn--ghost" onClick={onClose}>Cancel</button>
          <button className="btn" disabled={busy}>{busy ? "Saving…" : product ? "Save product" : "Add product"}</button>
        </div>
      </form>
    </div>
  );
}

function LookEditor({ look, products, onClose, onSaved }) {
  const toast = useToast();
  const [f, setF] = useState(() => look ? { ...look, pieces: look.pieces.map((p) => ({ ...p })) } : { title: "", intro: "", photo: null, pieces: [] });
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const setPiece = (i, patch) => setF((s) => ({ ...s, pieces: s.pieces.map((p, k) => (k === i ? { ...p, ...patch } : p)) }));
  // Each product appears once per look, so new rows start on a product not used yet.
  const unused = products.filter((p) => !f.pieces.some((pc) => pc.productId === p.id));
  const addPiece = () => { const p = unused[0]; if (p) setF((s) => ({ ...s, pieces: [...s.pieces, { productId: p.id, color: p.colors[0].name }] })); };

  const save = async (e) => {
    e.preventDefault(); setErr("");
    if (f.title.trim().length < 3) return setErr("Give the look a title.");
    if (f.pieces.length < 2) return setErr("A look needs at least two pieces.");
    if (file && file.size > MAX_PHOTO) return setErr("The photo is over 5 MB. Use a smaller one.");
    setBusy(true);
    try { await api.saveLook({ ...f, title: f.title.trim() }, file); toast(look ? "Look saved." : "Look added."); onSaved(); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  };

  return (
    <div className="modal" role="dialog" aria-modal="true" aria-label="Edit look" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <form className="modal__box" onSubmit={save} noValidate>
        <h2>{look ? "Edit look" : "Create a look"}</h2>
        <label className="field"><span>Title</span><input className="input" value={f.title} onChange={(e) => setF((s) => ({ ...s, title: e.target.value }))} placeholder="Monsoon trail day" /></label>
        <label className="field"><span>One line about the look</span><input className="input" value={f.intro} onChange={(e) => setF((s) => ({ ...s, intro: e.target.value }))} /></label>
        <div className="field"><span>Pieces</span>
          {f.pieces.map((pc, i) => {
            const prod = products.find((p) => p.id === pc.productId);
            return (
              <div key={i} className="piece-row">
                <select className="select" value={pc.productId} onChange={(e) => { const p = products.find((x) => x.id === Number(e.target.value)); setPiece(i, { productId: p.id, color: p.colors[0].name }); }}>
                  {products.filter((p) => p.id === pc.productId || !f.pieces.some((o) => o.productId === p.id)).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
                <select className="select" value={pc.color} onChange={(e) => setPiece(i, { color: e.target.value })}>
                  {(prod?.colors || []).map((c) => <option key={c.name}>{c.name}</option>)}
                </select>
                <button type="button" className="btn btn--ghost" onClick={() => setF((s) => ({ ...s, pieces: s.pieces.filter((_, k) => k !== i) }))} aria-label="Remove piece">×</button>
              </div>
            );
          })}
          {unused.length > 0
            ? <button type="button" className="link" style={{ justifySelf: "start" }} onClick={addPiece}>Add a piece</button>
            : <small>{products.length < 2 ? "Add at least two products to the shop to build a look." : "Every product is already in this look."}</small>}
        </div>
        <div className="field"><span>Model photo (optional)</span>
          <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setFile(e.target.files[0] || null)} />
          <small>A full-body photo of someone wearing the look, ideally against a plain wall.</small>
          {f.photo && !file && <label style={{ fontSize: 14 }}><input type="checkbox" onChange={(e) => setF((s) => ({ ...s, photo: e.target.checked ? null : look.photo }))} /> Remove the current photo</label>}
        </div>
        {err && <p className="err" role="alert">{err}</p>}
        <div className="modal__foot">
          <button type="button" className="btn btn--ghost" onClick={onClose}>Cancel</button>
          <button className="btn" disabled={busy}>{busy ? "Saving…" : look ? "Save look" : "Create look"}</button>
        </div>
      </form>
    </div>
  );
}

export default function Admin() {
  const { user, ready, authError, logout } = useAuth();
  const { products, taxonomy, reload } = useCatalog();
  const navigate = useNavigate();
  const toast = useToast();
  const [tab, setTab] = useState("Overview");
  const [orders, setOrders] = useState([]);
  const [looks, setLooks] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [editing, setEditing] = useState(null); // product | "new"
  const [editingLook, setEditingLook] = useState(null);
  const [statusFilter, setStatusFilter] = useState("Open");
  const [threads, setThreads] = useState([]);
  const loadThreads = useCallback(() => api.adminSupport().then(setThreads).catch(() => {}), []);
  const [q, setQ] = useState("");

  const load = useCallback(async () => {
    const [o, l, c] = await Promise.allSettled([api.adminOrders(), api.looks(), api.customers()]);
    if (o.status === "fulfilled") setOrders(o.value); else toast(o.reason.message, "err");
    if (l.status === "fulfilled") setLooks(l.value);
    if (c.status === "fulfilled") setCustomers(c.value);
  }, [toast]);
  // An admin session that didn't come through Google (or the authenticator code) can't open the panel.
  const gated = !!(user?.isAdmin && user.mfaRequired && user.sessionVerified === false);
  useEffect(() => { if (user?.isAdmin && !gated) load(); }, [user, gated, load]);
  useEffect(() => {
    if (!user?.isAdmin || gated) return undefined;
    loadThreads();
    const timer = setInterval(() => { if (!document.hidden) loadThreads(); }, MESSAGE_CHECK);
    return () => clearInterval(timer);
  }, [user, loadThreads]);

  const stats = useMemo(() => {
    const open = orders.filter(isOpen);
    return {
      revenue: orders.filter(sold).reduce((s, o) => s + o.total, 0),
      week: orders.filter((o) => sold(o) && Date.now() - new Date(o.createdAt).getTime() < 7 * DAY).reduce((s, o) => s + o.total, 0),
      count: orders.length,
      open: open.length,
      low: products.filter((p) => p.stock <= 5),
    };
  }, [orders, products]);

  if (!ready) return <PageSkeleton />;
  if (!user && authError) return <AuthUnavailable />;
  if (!user) return <Navigate to="/login?next=/admin" replace />;
  if (!user.isAdmin) return <div className="wrap center"><h1 className="display">Admins only</h1><p className="muted">Your account doesn't have access to the admin panel.</p></div>;
  if (gated) {
    return (
      <div className="dash dash--gate">
        <section className="dash__main">
          <header className="dash__top"><Link to="/" className="dash__logo"><Logo /></Link><span className="dash__me"><i aria-hidden="true">{(user.firstName?.[0] || user.name[0]).toUpperCase()}</i>{user.email}</span></header>
          <section className="dash__card google-gate">
            <h2>Sign in with Google to open the admin panel</h2>
            <p className="muted">To keep the shop safe, admins sign in with Google only. Google's 2-Step Verification then sends a code or a prompt to your phone.</p>
            <div className="tstep__row">
              <button className="btn" onClick={() => { logout(); navigate("/login?next=/admin"); }}>Sign in with Google</button>
              <a className="btn btn--line" href="https://myaccount.google.com/signinoptions/twosv" target="_blank" rel="noreferrer">Turn on Google 2-Step Verification</a>
            </div>
          </section>
        </section>
      </div>
    );
  }

  const setStatus = async (o, status) => {
    if (status === "Cancelled" && !window.confirm(`Cancel ${o.number}? Its stock goes back on sale and it can't be reopened.`)) return;
    try { const up = await api.setOrderStatus(o.id, status); setOrders((s) => s.map((x) => (x.id === o.id ? { ...x, ...up } : x))); toast(`${o.number} marked ${status.toLowerCase()}.`); }
    catch (x) { toast(x.message, "err"); }
  };
  const del = async (p) => {
    if (!window.confirm(`Delete ${p.name}? Past orders keep their record, but it disappears from the shop.`)) return;
    try { await api.deleteProduct(p.id); toast("Product deleted."); reload(); } catch (x) { toast(x.message, "err"); }
  };
  const delCustomer = async (c) => {
    if (!window.confirm(`Delete the account ${c.email}? This can't be undone. Their past orders stay in your records.`)) return;
    try { await api.deleteCustomer(c.id); toast("Account deleted."); load(); } catch (x) { toast(x.message, "err"); }
  };
  const delLook = async (l) => {
    if (!window.confirm(`Delete the look "${l.title}"?`)) return;
    try { await api.deleteLook(l.id); toast("Look deleted."); load(); } catch (x) { toast(x.message, "err"); }
  };

  const shownOrders = orders.filter((o) => statusFilter === "All" || (statusFilter === "Open" ? isOpen(o) : o.status === statusFilter));
  const shownProducts = products.filter((p) => !q || p.name.toLowerCase().includes(q.toLowerCase()));

  const orderRows = (list, editable) => (
    <div className="table-wrap">
      <table className="table">
        <thead><tr><th>Order</th><th>Customer</th><th>Items</th><th>Total</th><th>Status</th></tr></thead>
        <tbody>
          {list.map((o) => (
            <tr key={o.id}>
              <td><b>{o.number}</b><br /><span className="muted">{date(o.createdAt)}</span></td>
              <td>{o.customer.name}<br /><span className="muted">{o.customer.phone}{o.customer.city ? `, ${o.customer.city}` : ""}</span></td>
              <td>{o.items.map((i, k) => <div key={k}>{i.quantity} × {i.name}, {i.size}{i.color ? `, ${i.color}` : ""}</div>)}</td>
              <td>{money(o.total)}</td>
              <td>
                {editable ? (
                  <select className="select select--sm" value={o.status} onChange={(e) => setStatus(o, e.target.value)} aria-label={`Status of ${o.number}`}>
                    {[...STAGES, "Cancelled"].map((s) => <option key={s}>{s}</option>)}
                  </select>
                ) : o.status}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  const unread = threads.filter((t) => t.unread).length;

  return (
    <div className="dash">
      <aside className="dash__side">
        <Link to="/" className="dash__logo"><Logo /></Link>
        <nav className="dash__nav" aria-label="Admin sections">
          {TABS.map(([t, icon]) => (
            <button key={t} aria-current={tab === t ? "page" : undefined} onClick={(e) => { setTab(t); e.currentTarget.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" }); }}>
              <Icon d={icon} /><span>{t}</span>{t === "Orders" && stats.open > 0 && <small>{stats.open}</small>}{t === "Messages" && unread > 0 && <small>{unread}</small>}
            </button>
          ))}
        </nav>
        <div className="dash__foot">
          <Link to="/">View shop</Link>
          <button onClick={() => { logout(); toast("Signed out."); }}>Sign out</button>
        </div>
      </aside>

      <section className="dash__main">
        <header className="dash__top">
          <h1>{tab}</h1>
          <span className="dash__me"><i aria-hidden="true">{(user.firstName?.[0] || user.name[0]).toUpperCase()}</i>{user.email}</span>
        </header>

        {tab === "Overview" && (
          <>
            <div className="kpis">
              <div><span>Total sales</span><strong>{money(stats.revenue)}</strong><small>{money(stats.week)} in the last 7 days</small></div>
              <div><span>Orders</span><strong>{stats.count}</strong><small>{orders.filter((o) => o.status === "Cancelled").length} cancelled</small></div>
              <div><span>To deliver</span><strong>{stats.open}</strong><small>Waiting on you</small></div>
              <div><span>Products</span><strong>{products.length}</strong><small>{stats.low.length} low on stock</small></div>
            </div>
            <div className="dash__grid">
              <section className="dash__card">
                <h2>Sales, last 14 days</h2>
                <SalesChart orders={orders} />
              </section>
              <section className="dash__card">
                <h2>Orders by status</h2>
                <ul className="dash__list">
                  {[...STAGES, "Cancelled"].map((s) => <li key={s}><span>{s}</span><b>{orders.filter((o) => o.status === s).length}</b></li>)}
                </ul>
              </section>
            </div>
            <section className="dash__card">
              <h2>Latest orders</h2>
              {orders.length === 0 ? <p className="muted">No orders yet.</p> : orderRows(orders.slice(0, 5))}
            </section>
            {stats.low.length > 0 && (
              <section className="dash__card">
                <h2>Low stock</h2>
                <div className="rows">
                  {stats.low.map((p) => <button key={p.id} onClick={() => setEditing(p)}><span>{p.name}</span>{stockPill(p.stock)}</button>)}
                </div>
              </section>
            )}
          </>
        )}

        {tab === "Hero images" && <HeroEditor />}
        {tab === "Blog" && <AdminBlog />}
        {tab === "Messages" && <AdminMessages threads={threads} reload={loadThreads} />}
        {tab === "Categories" && <AdminCategories />}
        {tab === "Activity" && <AdminActivity />}
        {tab === "Security" && <AdminSecurity />}

        {tab === "Products" && (
          <>
            <div className="toolbar">
              <input className="input toolbar__search" placeholder="Search products" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search products" />
              <button className="btn" onClick={() => setEditing("new")}>Add product</button>
            </div>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th></th><th>Product</th><th>Type</th><th>Price</th><th>Stock</th><th></th></tr></thead>
                <tbody>
                  {shownProducts.map((p) => (
                    <tr key={p.id}>
                      <td><div className="tiny"><Media product={p} alt="" /></div></td>
                      <td><b>{p.name}</b><br /><span className="muted">{p.category}</span></td>
                      <td>{p.section}</td>
                      <td>{money(p.price)}</td>
                      <td>{stockPill(p.stock)}</td>
                      <td><div className="actions"><button onClick={() => setEditing(p)}>Edit</button><button className="danger" onClick={() => del(p)}>Delete</button></div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {tab === "Orders" && (
          <>
            <div className="toolbar">
              <label className="toolbar__filter">Show
                <select className="select select--sm" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                  {["Open", ...STAGES, "Cancelled", "All"].map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
            </div>
            {shownOrders.length === 0 ? <p className="muted">No orders here.</p> : orderRows(shownOrders, true)}
          </>
        )}

        {tab === "Looks" && (
          <>
            <div className="toolbar toolbar--end"><button className="btn" onClick={() => setEditingLook("new")}>Create look</button></div>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>Look</th><th>Pieces</th><th>Photo</th><th></th></tr></thead>
                <tbody>
                  {looks.map((l) => (
                    <tr key={l.id}>
                      <td><b>{l.title}</b><br /><span className="muted">{l.intro}</span></td>
                      <td>{resolveLook(l, products).map((x) => x.product.name).join(", ")}</td>
                      <td>{l.photo ? "Yes" : "No"}</td>
                      <td><div className="actions"><button onClick={() => setEditingLook(l)}>Edit</button><button className="danger" onClick={() => delLook(l)}>Delete</button></div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {tab === "Customers" && (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Name</th><th>Email</th><th>Joined</th><th>Orders</th><th></th></tr></thead>
              <tbody>
                {customers.map((c) => (
                  <tr key={c.id}>
                    <td>{c.name}{c.isAdmin && <span className="muted"> (admin)</span>}</td><td>{c.email}</td><td>{c.joined ? date(c.joined) : "—"}</td>
                    <td>{orders.filter((o) => o.customer.email === c.email).length}</td>
                    <td><div className="actions">{c.id !== user.id && <button className="danger" onClick={() => delCustomer(c)}>Delete</button>}</div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {editing && <ProductEditor product={editing === "new" ? null : editing} taxonomy={taxonomy} goToCategories={() => { setEditing(null); setTab("Categories"); }} onClose={() => setEditing(null)} onSaved={(keep) => { reload(); if (!keep) setEditing(null); }} />}
      {editingLook && <LookEditor look={editingLook === "new" ? null : editingLook} products={products} onClose={() => setEditingLook(null)} onSaved={() => { setEditingLook(null); load(); }} />}
    </div>
  );
}
