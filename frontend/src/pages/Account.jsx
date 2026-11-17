import { useEffect, useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../state/auth";
import { useCatalog } from "../state/catalog";
import { useToast } from "../state/toast";
import { useWishlist } from "../state/wishlist";
import OrderCard from "../components/OrderCard";
import { AuthUnavailable, PageSkeleton } from "../components/PageState";
import ProductCard from "../components/ProductCard";
import { api } from "../api";
import { date } from "../lib/format";

const TABS = ["Orders", "Saved", "Details", "Address"];
const isActive = (o) => o.status !== "Delivered" && o.status !== "Cancelled";

function Details({ user }) {
  const { update } = useAuth();
  const toast = useToast();
  const [name, setName] = useState({ firstName: user.firstName || "", lastName: user.lastName || "" });
  const set = (k) => (e) => setName((s) => ({ ...s, [k]: e.target.value }));
  const save = async (e) => {
    e.preventDefault();
    try { await update(name); toast("Details saved."); } catch (x) { toast(x.message, "err"); }
  };
  return (
    <form className="prof__form" onSubmit={save}>
      <div className="row2">
        <label className="field"><span>First name</span><input className="input" value={name.firstName} onChange={set("firstName")} autoComplete="given-name" /></label>
        <label className="field"><span>Last name</span><input className="input" value={name.lastName} onChange={set("lastName")} autoComplete="family-name" /></label>
      </div>
      <label className="field"><span>Email</span><input className="input" value={user.email} readOnly aria-readonly="true" /></label>
      <button className="btn">Save details</button>
    </form>
  );
}

function Address() {
  const toast = useToast();
  const [a, setA] = useState(null);
  useEffect(() => {
    let live = true;
    api.getAddress().then((x) => { if (live) setA(x); }).catch(() => { if (live) setA({ phone: "", address: "", city: "" }); });
    return () => { live = false; };
  }, []);
  if (!a) return <div className="skeleton prof__loading" />;
  const set = (k) => (e) => setA((s) => ({ ...s, [k]: e.target.value }));
  const save = async (e) => {
    e.preventDefault();
    try { await api.saveAddress({ ...a, phone: a.phone.replace(/\s/g, "") }); toast("Address saved."); } catch (x) { toast(x.message, "err"); }
  };
  return (
    <form className="prof__form" onSubmit={save}>
      <label className="field"><span>Mobile number</span><input className="input" inputMode="tel" value={a.phone} onChange={set("phone")} autoComplete="tel" /></label>
      <label className="field"><span>Address</span><input className="input" value={a.address} onChange={set("address")} autoComplete="street-address" /></label>
      <label className="field"><span>City</span><input className="input" value={a.city} onChange={set("city")} autoComplete="address-level2" /></label>
      <button className="btn">Save address</button>
    </form>
  );
}

export default function Account() {
  const { user, ready, authError, logout } = useAuth();
  const { products } = useCatalog();
  const { has } = useWishlist();
  const toast = useToast();
  const [params] = useSearchParams();
  const placed = params.get("placed");
  const [tab, setTab] = useState("Orders");
  const [orders, setOrders] = useState(null);

  useEffect(() => {
    if (!user) return;
    api.myOrders().then(setOrders).catch((e) => { setOrders([]); toast(e.message, "err"); });
  }, [user, toast]);

  if (!ready) return <PageSkeleton />;
  if (!user && authError) return <AuthUnavailable />;
  if (!user) return <Navigate to="/login?next=/account" replace />;

  const initials = ((user.firstName?.[0] || user.name[0]) + (user.lastName?.[0] || "")).toUpperCase();
  const title = [user.firstName, user.lastName].filter(Boolean).join(" ") || "Your account";
  const saved = products.filter((p) => has(p.id));
  const active = orders?.filter(isActive).length ?? 0;

  return (
    <div className="page">
      <div className="wrap">
        <header className="prof">
          <span className="prof__avatar" aria-hidden="true">{initials}</span>
          <div className="prof__who">
            <h1>{title}</h1>
            <p>{user.email}{user.joined ? `. Member since ${date(user.joined)}` : ""}</p>
          </div>
          <div className="prof__actions">
            {user.isAdmin && <Link className="btn btn--ghost" to="/admin">Admin</Link>}
            <button className="btn btn--ghost" onClick={() => { logout(); toast("Signed out."); }}>Sign out</button>
          </div>
        </header>

        <div className="stats">
          <div className="stat"><span>Orders</span><strong>{orders?.length ?? "–"}</strong></div>
          <div className="stat"><span>On the way</span><strong>{orders ? active : "–"}</strong></div>
          <div className="stat"><span>Saved</span><strong>{saved.length}</strong></div>
        </div>

        {placed && <p className="notice prof__notice">Thank you. Order <b>{placed}</b> is placed. We'll call you before delivery, and you can follow it here.</p>}

        <div className="tabs" role="tablist" aria-label="Your account">
          {TABS.map((t) => <button key={t} role="tab" className="tab" aria-selected={tab === t} onClick={() => setTab(t)}>{t}</button>)}
        </div>

        {tab === "Orders" && (orders === null ? <div className="skeleton prof__loading" /> : orders.length === 0 ? (
          <div className="empty"><strong>No orders yet</strong><span>When you order, you can follow every step here.</span><Link to="/shop" className="btn">Start shopping</Link></div>
        ) : (
          <div className="orders">{orders.map((o) => <OrderCard key={o.id} order={o} highlight={o.number === placed} />)}</div>
        ))}

        {tab === "Saved" && (saved.length === 0 ? (
          <div className="empty"><strong>Nothing saved yet</strong><span>Tap Favourite on a product to keep it here.</span><Link to="/shop" className="btn">Browse the shop</Link></div>
        ) : (
          <div className="grid">{saved.map((p) => <ProductCard key={p.id} product={p} />)}</div>
        ))}

        {tab === "Details" && <Details user={user} />}
        {tab === "Address" && <Address />}
      </div>
    </div>
  );
}
