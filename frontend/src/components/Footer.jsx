import { Link } from "react-router-dom";
import { Logo } from "./Logo";
import { BRAND, whatsappUrl } from "../data/catalog";

export default function Footer() {
  return (
    <footer className="ftr">
      <div className="wrap ftr__inner">
        <div className="ftr__brand">
          <span className="ftr__logo"><Logo /></span>
          <p>{BRAND.tagline}. Made in Nepal.</p>
        </div>
        <nav className="ftr__links" aria-label="Footer">
          <Link to="/shop">Shop</Link>
          <Link to="/looks">Looks</Link>
          <Link to="/blog">Blog</Link>
          <Link to="/about">About</Link>
          <Link to="/account">Track order</Link>
          <Link to="/help/shipping">Delivery</Link>
          <Link to="/help/sizing">Size guide</Link>
          <a href={BRAND.instagram} target="_blank" rel="noreferrer">Instagram</a>
          {whatsappUrl && <a href={whatsappUrl} target="_blank" rel="noreferrer">WhatsApp</a>}
        </nav>
      </div>
      <div className="wrap ftr__bottom">
        <span>© {new Date().getFullYear()} Shikhar Outdoor</span>
        <span>
          <a href={BRAND.founder.url} target="_blank" rel="noreferrer">{BRAND.founder.handle}</a>
          <a href={BRAND.maker.url} target="_blank" rel="noreferrer">{BRAND.maker.handle}</a>
          <Link to="/help/terms">Terms</Link>
        </span>
      </div>
    </footer>
  );
}
