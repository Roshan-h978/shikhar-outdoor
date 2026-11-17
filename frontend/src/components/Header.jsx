import { useCallback, useEffect, useRef, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { Logo } from "./Logo";
import { Backpack, Close, Menu, Search, User } from "./Icons";
import SearchPanel from "./SearchPanel";
import { useCart } from "../state/cart";
import { useAuth } from "../state/auth";
import { BRAND } from "../data/catalog";
import { useCatalog } from "../state/catalog";
import { categoryLink, shopCategories } from "../lib/taxonomy";

const MAX_NAV_CATEGORIES = 4; // more than this would crowd the header; the rest are in the shop filters

export default function Header() {
  const { count, setOpen } = useCart();
  const { user } = useAuth();
  const { products, taxonomy, status } = useCatalog();
  const NAV = [
    { to: "/shop", label: "Shop" },
    ...shopCategories(taxonomy, products, status === "ready").slice(0, MAX_NAV_CATEGORIES).map((c) => ({ to: categoryLink(c), label: c })),
    { to: "/blog", label: "Blog" },
    { to: "/about", label: "About" },
  ];
  const [scrolled, setScrolled] = useState(false);
  const [menu, setMenu] = useState(false);
  const [search, setSearch] = useState(false);
  const [bump, setBump] = useState(false);
  const loc = useLocation();
  const prev = useRef(count);

  useEffect(() => { const f = () => setScrolled(window.scrollY > 8); f(); window.addEventListener("scroll", f, { passive: true }); return () => window.removeEventListener("scroll", f); }, []);
  useEffect(() => { setMenu(false); setSearch(false); }, [loc.pathname, loc.search]);
  useEffect(() => {
    if (count > prev.current) { setBump(true); const t = setTimeout(() => setBump(false), 400); prev.current = count; return () => clearTimeout(t); }
    prev.current = count;
  }, [count]);
  useEffect(() => { document.body.style.overflow = menu || search ? "hidden" : ""; }, [menu, search]);

  // Ctrl+K or / opens search from anywhere, unless the shopper is typing in a field.
  useEffect(() => {
    const open = (e) => {
      const typing = /INPUT|TEXTAREA|SELECT/.test(e.target.tagName);
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setSearch(true); }
      else if (e.key === "/" && !typing) { e.preventDefault(); setSearch(true); }
    };
    window.addEventListener("keydown", open);
    return () => window.removeEventListener("keydown", open);
  }, []);

  const closeMenu = () => setMenu(false);
  const closeSearch = useCallback(() => setSearch(false), []);

  const isActive = (to) => {
    const [path, qs] = to.split("?");
    if (path !== loc.pathname) return false;
    if (!qs) return !loc.search.includes("category=");
    return new URLSearchParams(loc.search).get("category") === new URLSearchParams(qs).get("category");
  };

  return (
    <>
      <header className={`hdr ${scrolled ? "is-scrolled" : ""}`}>
        <div className="wrap hdr__inner">
          <button className="iconbtn burger" onClick={() => setMenu(true)} aria-label="Open menu"><Menu /></button>
          <Link to="/" className="hdr__logo" aria-label="Shikhar Outdoor home"><Logo /></Link>
          <nav className="hdr__nav" aria-label="Main">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} className={() => `hdr__link ${isActive(n.to) ? "active" : ""}`}>
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="hdr__actions">
            <button className="hsearch" onClick={() => setSearch(true)} aria-label="Search products">
              <Search /><span>Search</span><kbd>Ctrl K</kbd>
            </button>
            {user ? (
              <Link to="/account" className="hme" aria-label="Your account">{(user.firstName?.[0] || user.name[0]).toUpperCase()}</Link>
            ) : (
              <Link to="/login" className="hsign" aria-label="Sign in"><User /><span>Sign in</span></Link>
            )}
            <button className={`hpack ${bump ? "bump" : ""}`} onClick={() => setOpen(true)} aria-label={`Your pack, ${count} ${count === 1 ? "item" : "items"}`}>
              <Backpack />{count > 0 && <span>{count}</span>}
            </button>
          </div>
        </div>
      </header>

      <div className={`drawer ${menu ? "open" : ""}`} aria-hidden={!menu}>
        <div className="drawer__scrim" onClick={closeMenu} />
        <div className="drawer__sheet" role="dialog" aria-label="Menu">
          <div className="drawer__top">
            <span className="drawer__logo"><Logo /></span>
            <button className="iconbtn" onClick={closeMenu} aria-label="Close menu"><Close /></button>
          </div>
          <nav className="drawer__links" aria-label="Mobile">
            <Link to="/" onClick={closeMenu}>Home</Link>
            {NAV.map((n) => <Link key={n.to} to={n.to} onClick={closeMenu}>{n.label}</Link>)}
            <Link to="/looks" onClick={closeMenu}>Looks</Link>
            <Link to="/account" onClick={closeMenu}>{user ? "My orders" : "Sign in"}</Link>
            {user?.isAdmin && <Link to="/admin" onClick={closeMenu}>Admin</Link>}
          </nav>
          <p className="drawer__foot">{BRAND.tagline}. Made in Nepal.</p>
        </div>
      </div>
      {search && <SearchPanel onClose={closeSearch} />}
    </>
  );
}
