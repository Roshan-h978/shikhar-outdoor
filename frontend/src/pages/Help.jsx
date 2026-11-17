import { Link, useParams } from "react-router-dom";
import { BRAND, FREE_SHIPPING_OVER, SHIPPING_FEE, SIZE_CHART } from "../data/catalog";
import { money } from "../lib/format";

const PAGES = {
  shipping: {
    title: "Delivery and returns",
    body: (
      <>
        <p>We deliver everywhere in Nepal. Orders inside the Kathmandu valley usually arrive in 1–2 working days, other cities in 3–5.</p>
        <p>Delivery is free on orders over {money(FREE_SHIPPING_OVER)}. Below that it costs {money(SHIPPING_FEE)}.</p>
        <h2>Exchanges</h2>
        <p>If the size is wrong, message us within 7 days of delivery with your order number. Keep the tags on and the item unworn, and we will swap it.</p>
        <h2>Payment</h2>
        <p>Pay cash or by QR to the rider when your parcel arrives. Online payment with eSewa and Khalti is coming soon.</p>
      </>
    ),
  },
  sizing: {
    title: "Size guide",
    body: (
      <>
        <p>Measure over a thin base layer. If you are between sizes and plan to layer a fleece underneath, size up.</p>
        <div className="table-wrap" style={{ margin: "16px 0" }}>
          <table className="table" style={{ minWidth: 0 }}>
            <thead><tr><th>Size</th><th>Chest (cm)</th><th>Waist (cm)</th><th>Height (cm)</th></tr></thead>
            <tbody>
              {SIZE_CHART.map((r) => (
                <tr key={r.size}><td>{r.size}</td><td>{r.chest}</td><td>{r.waist}</td><td>{r.height}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>Pants sizes (28–36) are your waist in inches.</p>
      </>
    ),
  },
  care: {
    title: "Care for your gear",
    body: (
      <>
        <h2>Down jackets</h2><p>Wash cold on a gentle cycle with down wash, then tumble dry low with two clean tennis balls until fully dry.</p>
        <h2>Shells</h2><p>Wash with a technical cleaner, never fabric softener. Tumble dry low for 20 minutes to refresh the water repellency.</p>
        <h2>Fleece and base layers</h2><p>Wash cold inside out and dry flat in the shade. Merino does not need washing after every day on the trail.</p>
      </>
    ),
  },
  terms: {
    title: "Terms and privacy",
    body: (
      <>
        <p>By placing an order you confirm the delivery details are correct and that someone will be available to receive and pay for the parcel.</p>
        <h2>Your data</h2>
        <p>We keep your name, phone, address and order history to deliver your orders and handle exchanges. We do not sell your data. Ask us to delete your account at any time at {BRAND.email}.</p>
        <h2>Prices</h2>
        <p>Prices are in Nepalese rupees and include VAT where applicable.</p>
      </>
    ),
  },
};

export default function Help() {
  const { topic } = useParams();
  const page = Object.hasOwn(PAGES, topic) ? PAGES[topic] : null;
  if (!page) return <NotFound />;
  return (
    <div className="page"><div className="wrap prose"><h1>{page.title}</h1>{page.body}<p style={{ marginTop: 32 }}>Still need help? Email <a className="link" href={`mailto:${BRAND.email}`}>{BRAND.email}</a>.</p></div></div>
  );
}

export function NotFound() {
  return (
    <div className="wrap center">
      <h1 className="display" style={{ fontSize: "clamp(2.2rem, 1.6rem + 2.4vw, 3.4rem)" }}>Off the trail</h1>
      <p className="muted">This page doesn't exist. Head back to the shop to find your way.</p>
      <Link to="/" className="btn">Go to the home page</Link>
    </div>
  );
}
