import { sized } from "../lib/img";
import { useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useCart } from "../state/cart";
import { Close } from "./Icons";
import { money } from "../lib/format";
import { FREE_SHIPPING_OVER } from "../data/catalog";

export function CartLine({ item, onQty, onRemove, compact, atLimit }) {
  return (
    <div className="line">
      <div className="line__img">{item.image ? <img src={sized(item.image, 320)} alt="" loading="lazy" decoding="async" /> : <span className="nophoto" />}</div>
      <div>
        <div className="line__name">{item.name}</div>
        <div className="line__meta">Size {item.size}{item.color ? `, ${item.color.name}` : ""}{compact ? `, qty ${item.qty}` : ""}</div>
        {!compact && (
          <>
            <div className="qty">
              <button onClick={() => onQty(item.qty - 1)} disabled={item.qty <= 1} aria-label="One fewer">−</button>
              <span aria-live="polite">{item.qty}</span>
              <button onClick={() => onQty(item.qty + 1)} disabled={atLimit} aria-label="One more">+</button>
            </div>
            <button className="line__remove" onClick={onRemove}>Remove</button>
          </>
        )}
      </div>
      <strong className="price">{money(item.price * item.qty)}</strong>
    </div>
  );
}

export default function CartDrawer() {
  const { items, open, setOpen, setQty, remove, canAddTo, subtotal, toFree, count } = useCart();
  const navigate = useNavigate();
  useEffect(() => {
    if (!open) return;
    const esc = (e) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open, setOpen]);
  return (
    <div className={`panel ${open ? "open" : ""}`} aria-hidden={!open}>
      <div className="panel__scrim" onClick={() => setOpen(false)} />
      <aside className="panel__sheet" role="dialog" aria-label="Your pack">
        <div className="panel__head">
          <h2>Your pack ({count})</h2>
          <button className="iconbtn" onClick={() => setOpen(false)} aria-label="Close pack"><Close /></button>
        </div>
        <div className="panel__body">
          {items.length === 0 ? (
            <div className="empty">
              <strong>Your pack is empty</strong>
              <span>Pieces you add will show up here.</span>
              <Link to="/shop" className="btn" onClick={() => setOpen(false)}>Browse the shop</Link>
            </div>
          ) : items.map((i) => (
            <CartLine key={i.key} item={i} atLimit={!canAddTo(i)} onQty={(q) => setQty(i.key, q)} onRemove={() => remove(i.key)} />
          ))}
        </div>
        {items.length > 0 && (
          <div className="panel__foot">
            <div className="freebar">
              {toFree > 0 ? <>Add <b>{money(toFree)}</b> more for free delivery.</> : <>You get <b>free delivery</b> inside Nepal.</>}
              <div className="freebar__track"><div className="freebar__fill" style={{ width: `${Math.min(100, (subtotal / FREE_SHIPPING_OVER) * 100)}%` }} /></div>
            </div>
            <div className="sumrow sumrow--total"><span>Subtotal</span><span>{money(subtotal)}</span></div>
            <button className="btn btn--block" onClick={() => { setOpen(false); navigate("/checkout"); }}>Go to checkout</button>
          </div>
        )}
      </aside>
    </div>
  );
}
