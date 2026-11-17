import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import BlogCard from "../components/BlogCard";
import HeroGeometry from "../components/HeroGeometry";
import HeroSlides from "../components/HeroSlides";
import ProductCard from "../components/ProductCard";
import { BRAND, FREE_SHIPPING_OVER, SHIPPING_FEE } from "../data/catalog";
import { categoryLink, countFor as countIn } from "../lib/taxonomy";
import { money } from "../lib/format";
import { useCatalog } from "../state/catalog";
import "../styles/home.css";

const PROMISES = [
  ["Pay on arrival", "Cash or QR to the rider. Nothing to pay first."],
  ["7-day size exchange", "Tags on and unworn, and we swap it."],
  [`Free over ${money(FREE_SHIPPING_OVER)}`, `Delivery is ${money(SHIPPING_FEE)} below that.`],
  ["Made in Nepal", "Sent from Kathmandu in 1–2 days."],
];

const Arrow = () => <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 12h15M13 6l6 6-6 6" /></svg>;

export default function Home() {
  const { products, taxonomy } = useCatalog();
  const [slides, setSlides] = useState([]);
  const [stories, setStories] = useState([]);
  const live = products.filter((p) => p.stock > 0);
  const newIn = [...live].sort((a, b) => Number(!!b.badge) - Number(!!a.badge)).slice(0, 4);
  // same rule as the shop filter: unisex pieces count for men and women too
  const countFor = (c) => countIn(live, c);
  const shopBy = taxonomy.categories.map((c) => c.name).filter((c) => countFor(c) > 0);

  useEffect(() => {
    api.heroImages().then(setSlides).catch(() => setSlides([]));
    api.blogPosts().then((list) => setStories(list.slice(0, 3))).catch(() => setStories([]));
  }, []);

  const root = useRef(null);
  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) return;
    root.current.classList.add("home--rise");
    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("is-in"); io.unobserve(e.target); }
    }), { threshold: 0.12 });
    root.current.querySelectorAll("[data-rise]:not(.is-in)").forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [newIn.length]);

  return (
    <div className="home" ref={root}>
      <section className={`edit ${slides.length ? "edit--photo" : ""}`} aria-labelledby="edit-title">
        {slides.length ? <HeroSlides images={slides} /> : <HeroGeometry />}
        <div className="wrap edit__inner">
          <p className="edit__line">Trekking clothing, made in Nepal</p>
          <div className="edit__title">
            <p>Built for cold mornings, wind on the pass and long days on foot.</p>
            <h1 id="edit-title"><span>Shikhar</span> <span>Outdoor</span></h1>
            <Link to="/shop" className="edit__cta">Explore gear <span><Arrow /></span></Link>
          </div>
        </div>
      </section>

      <div className="wrap">
        <ul className="trust3" aria-label="How buying from us works">
          {PROMISES.map(([title, text], i) => <li key={title} data-rise style={{ "--n": i }}><b>{title}</b><span>{text}</span></li>)}
        </ul>

        {newIn.length > 0 && (
          <>
            <section className="home__sec" aria-labelledby="new-title">
              <div className="home__head">
                <h2 id="new-title">New in</h2>
                <Link to="/shop" className="link">View all {products.length} pieces</Link>
              </div>
              <div className="grid">{newIn.map((p, i) => <div key={p.id} data-rise style={{ "--n": i }}><ProductCard product={p} /></div>)}</div>
            </section>

            <section className="home__sec" aria-labelledby="shopby-title">
              <div className="home__head"><h2 id="shopby-title">Shop by</h2></div>
              <div className="shopby">
                {shopBy.map((c, i) => (
                  <Link key={c} to={categoryLink(c)} data-rise style={{ "--n": i }}>
                    <span><b>{c}</b><small>{countFor(c)} pieces</small></span>
                    <i><Arrow /></i>
                  </Link>
                ))}
              </div>
            </section>
          </>
        )}

        {stories.length > 0 && (
          <section className="home__sec home__journal" aria-labelledby="journal-title">
            <div className="home__head">
              <h2 id="journal-title">From the journal</h2>
              <Link to="/blog" className="link">All stories</Link>
            </div>
            <div className="blog__grid">{stories.map((p) => <BlogCard key={p.id} post={p} />)}</div>
          </section>
        )}

        <section className="story" aria-labelledby="story-title">
          <div data-rise>
            <h2 id="story-title">Made in Nepal, for Nepal’s trails</h2>
            <p>Shikhar Outdoor is a Nepali brand. Every piece is designed and made by {BRAND.maker.handle}, for cold mornings and long days on foot.</p>
            <Link to="/about" className="btn btn--ghost">Our story</Link>
          </div>
        </section>
      </div>
    </div>
  );
}
