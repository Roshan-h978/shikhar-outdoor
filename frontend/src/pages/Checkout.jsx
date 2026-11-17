import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useCart } from "../state/cart";
import { useAuth } from "../state/auth";
import { useToast } from "../state/toast";
import { useCatalog } from "../state/catalog";
import { CartLine } from "../components/CartDrawer";
import { AuthUnavailable, PageSkeleton } from "../components/PageState";
import { api } from "../api";
import { money } from "../lib/format";

// What the customer can do about each refusal. The server's sentence says what went wrong.
const NEXT_STEP = {
  out_of_stock: "Open your pack and lower the quantity or remove it.",
  quantity_limit: "Open your pack and lower the quantity.",
  bad_size: "Remove it from your pack and add it again in another size.",
  bad_color: "Remove it from your pack and add it again in another colour.",
};

const CITIES = ["Kathmandu", "Lalitpur", "Bhaktapur", "Pokhara", "Chitwan", "Butwal", "Biratnagar", "Dharan", "Dhangadhi", "Tikapur", "Nepalgunj", "Hetauda", "Birgunj", "Janakpur", "Other"];

export default function Checkout() {
  const cart = useCart();
  const { user, ready, authError } = useAuth();
  const { reload } = useCatalog();
  const toast = useToast();
  const navigate = useNavigate();
  const [f, setF] = useState({ full_name: "", phone: "", address: "", city: "Kathmandu", note: "" });
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [orderError, setOrderError] = useState("");
  const typed = useRef({}); // fields the customer has touched: the saved address must not replace them

  useEffect(() => {
    if (!user) return;
    setF((s) => ({ ...s, full_name: s.full_name || user.name || "" }));
    let stale = false;
    api.getAddress().then((a) => {
      if (stale) return;
      const saved = (k, s) => (!typed.current[k] && a[k]) || s[k];
      setF((s) => ({ ...s, phone: saved("phone", s), address: saved("address", s), city: saved("city", s) }));
    }).catch(() => {});
    return () => { stale = true; };
  }, [user]);

  if (!ready) return <PageSkeleton />;
  if (!user && authError) return <AuthUnavailable />;
  if (!user) return <Navigate to="/login?next=/checkout" replace />;
  if (cart.items.length === 0) return (
    <div className="wrap center"><h1 className="display">Your cart is empty</h1><p className="muted">Add something to your cart before checking out.</p><Link to="/shop" className="btn">Browse the shop</Link></div>
  );

  const set = (k) => (e) => { typed.current[k] = true; setF((s) => ({ ...s, [k]: e.target.value })); };
  const validate = () => {
    const e = {};
    if (f.full_name.trim().length < 2) e.full_name = "Enter the name of the person receiving the parcel.";
    if (!/^(\+?977[- ]?)?9[78]\d{8}$/.test(f.phone.replace(/\s/g, ""))) e.phone = "Enter a Nepal mobile number, for example 98XXXXXXXX.";
    if (f.address.trim().length < 5) e.address = "Add the street, tole or nearest landmark.";
    setErrors(e);
    return !Object.keys(e).length;
  };

  const place = async (ev) => {
    ev.preventDefault();
    if (!validate()) return;
    setOrderError("");
    setBusy(true);
    try {
      const phone = f.phone.replace(/\s/g, "");
      const shipping = { ...f, phone, full_name: f.full_name.trim(), payment_method: "Cash on delivery" };
      const order = await api.placeOrder({ items: cart.items, shipping });
      api.saveAddress({ phone, address: f.address, city: f.city }).catch(() => {});
      cart.clear();
      reload();
      toast(`Order ${order.number} placed.`);
      navigate(`/account?placed=${order.number}`);
    } catch (err) {
      setOrderError([err.message, NEXT_STEP[err.code]].filter(Boolean).join(" "));
    } finally { setBusy(false); }
  };

  return (
    <div className="page">
      <div className="wrap">
        <h1>Checkout</h1>
        <p className="lead">We deliver across Nepal. Kathmandu valley in 1–2 days, other cities in 3–5.</p>
        <form className="two" onSubmit={place} noValidate>
          <div className="box">
            <h2>Delivery details</h2>
            <label className="field"><span>Full name</span><input className="input" value={f.full_name} onChange={set("full_name")} autoComplete="name" /></label>
            {errors.full_name && <p className="err">{errors.full_name}</p>}
            <label className="field"><span>Mobile number</span><input className="input" value={f.phone} onChange={set("phone")} inputMode="tel" autoComplete="tel" placeholder="98XXXXXXXX" /><small>The rider calls this number before delivery.</small></label>
            {errors.phone && <p className="err">{errors.phone}</p>}
            <label className="field"><span>City</span>
              <select className="select" value={f.city} onChange={set("city")}>{CITIES.map((c) => <option key={c}>{c}</option>)}</select>
            </label>
            <label className="field"><span>Address</span><input className="input" value={f.address} onChange={set("address")} autoComplete="street-address" placeholder="Tole, street, nearest landmark" /></label>
            {errors.address && <p className="err">{errors.address}</p>}
            <label className="field"><span>Note for the rider (optional)</span><textarea className="textarea" value={f.note} onChange={set("note")} maxLength={300} /></label>

            <h2 style={{ marginTop: 24 }}>Payment</h2>
            <div className="pay">
              <label><input type="radio" name="pay" defaultChecked /> <span><b>Cash on delivery</b><br /><small className="muted">Pay the rider in cash or by QR when the parcel arrives.</small></span></label>
              <label aria-disabled="true"><input type="radio" name="pay" disabled /> <span><b>eSewa or Khalti</b><br /><small className="muted">Coming soon.</small></span></label>
            </div>
          </div>

          <div className="box" style={{ position: "sticky", top: "calc(var(--hdr-h) + 16px)" }}>
            <h2>Your order</h2>
            {cart.items.map((i) => <CartLine key={i.key} item={i} compact />)}
            <div style={{ display: "grid", gap: 8, margin: "16px 0" }}>
              <div className="sumrow"><span>Subtotal</span><span>{money(cart.subtotal)}</span></div>
              <div className="sumrow"><span>Delivery</span><span>{cart.shipping ? money(cart.shipping) : "Free"}</span></div>
              <div className="sumrow sumrow--total"><span>Total</span><span>{money(cart.total)}</span></div>
            </div>
            {orderError && <p className="err" role="alert">{orderError}</p>}
            <button className="btn btn--block" disabled={busy}>{busy ? "Placing order…" : `Place order, ${money(cart.total)}`}</button>
            <p className="muted fine">By placing the order you agree to our <Link className="link" to="/help/terms">terms</Link>.</p>
          </div>
        </form>
      </div>
    </div>
  );
}
