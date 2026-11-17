import { Link } from "react-router-dom";
import { BRAND, whatsappUrl } from "../data/catalog";

const place = encodeURIComponent(BRAND.address);

export default function About() {
  return (
    <div className="page">
      <div className="wrap about">
        <h1>Shikhar means summit</h1>
        <div className="prose">
          {/* Edit this story to match the brand's own words. */}
          <p className="about__lead">Shikhar Outdoor is an outdoor clothing brand from Nepal, built for explorers. {BRAND.tagline}.</p>
          <p>We make clothing for people who walk Nepal's trails, from a weekend hike above the valley to a high pass on a long trek. Every piece is designed around layering, packability and the cold that comes fast after sunset in the mountains.</p>
          <p>Each piece carries an altitude rating, so choosing is simple: tell us where you're going and we'll show you what works there.</p>
        </div>
        <dl className="about__people">
          <div><dt>{BRAND.founder.role}</dt><dd><a href={BRAND.founder.url} target="_blank" rel="noreferrer">{BRAND.founder.handle}</a></dd></div>
          <div><dt>{BRAND.maker.role}</dt><dd><a href={BRAND.maker.url} target="_blank" rel="noreferrer">{BRAND.maker.handle}</a></dd></div>
          <div><dt>Find us at</dt><dd>{BRAND.address}</dd></div>
          {whatsappUrl && <div><dt>Chat with us</dt><dd><a href={whatsappUrl} target="_blank" rel="noreferrer">WhatsApp</a></dd></div>}
        </dl>
        <section className="about__map" aria-labelledby="find-us">
          <div className="about__mapHead">
            <h2 id="find-us">Find us</h2>
            <a className="link" href={`https://www.google.com/maps/search/?api=1&query=${place}`} target="_blank" rel="noreferrer">Open in Google Maps</a>
          </div>
          <iframe title={`Map of ${BRAND.city}`} src={`https://www.google.com/maps?q=${place}&output=embed`} loading="lazy" referrerPolicy="no-referrer-when-downgrade" />
        </section>
        <Link to="/shop" className="btn btn--ghost">Shop the collection</Link>
      </div>
    </div>
  );
}
