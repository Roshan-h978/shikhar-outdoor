import { STAGES } from "../api";
import { money, date } from "../lib/format";

export default function OrderCard({ order, highlight, children }) {
  const idx = Math.max(0, STAGES.indexOf(order.status));
  const cancelled = order.status === "Cancelled"; // not a stage: status_index stays 0
  return (
    <article className="order" style={highlight ? { outline: "2px solid var(--ok)" } : undefined}>
      <div className="order__head">
        <div><strong>{order.number}</strong><div className="muted fine">Placed {date(order.createdAt)}</div></div>
        <div style={{ textAlign: "right" }}>
          <div><b>{money(order.total)}</b></div>
          <div className="muted fine">{cancelled || order.status === "Delivered" ? order.status : `Arrives by ${date(order.eta)}`}</div>
        </div>
      </div>
      {cancelled ? <p className="pill pill--bad">This order was cancelled.</p> : (
        <ol className="track" aria-label={`Order status: ${order.status}`}>
          {STAGES.map((s, i) => <li key={s} className={i <= idx ? "done" : ""}>{s}</li>)}
        </ol>
      )}
      <div className="order__items">
        {order.items.map((i, k) => <div key={k}>{i.quantity} × {i.name}, size {i.size}{i.color ? `, ${i.color}` : ""} <span className="muted">{money(i.price * i.quantity)}</span></div>)}
      </div>
      {order.customer?.address && <p className="muted fine">To {order.customer.name}, {order.customer.address}, {order.customer.city}. {order.payment}.</p>}
      {children}
    </article>
  );
}
