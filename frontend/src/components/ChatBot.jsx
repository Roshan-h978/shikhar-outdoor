import { useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import ChatTeam from "./ChatTeam";
import { Close } from "./Icons";
import Media from "./Media";
import { HELP_HIDDEN_ON } from "../data/catalog";
import { reply, STARTERS } from "../lib/chatbot";
import { money, productPath } from "../lib/format";
import { useSupport } from "../lib/useSupport";
import { useAuth } from "../state/auth";
import { useCatalog } from "../state/catalog";
import "../styles/chat.css";

const WELCOME = { from: "bot", text: "Namaste! I'm the Shikhar guide. I can track an order, suggest a size, or help you pick gear for your trek.", chips: STARTERS };
const THINKING = 450; // ms, long enough to read as a reply rather than a page change

function Message({ m, onChip, onLeave, onTeam }) {
  return (
    <div className={`chat__msg chat__msg--${m.from}`}>
      <p>{m.text}</p>
      {m.products?.map((p) => (
        <Link key={p.id} to={productPath(p)} className="chat__product" onClick={onLeave}>
          <span className="chat__thumb"><Media product={p} alt="" /></span>
          <span><b>{p.name}</b><small>{money(p.price)}</small></span>
        </Link>
      ))}
      {m.links?.length > 0 && (
        <div className="chat__links">
          {m.links.map((l) => {
            if (l.team) return <button key={l.label} onClick={onTeam}>{l.label}</button>;
            if (l.to) return <Link key={l.label} to={l.to} onClick={onLeave}>{l.label}</Link>;
            return <a key={l.label} href={l.href} target="_blank" rel="noreferrer">{l.label}</a>;
          })}
        </div>
      )}
      {m.chips?.length > 0 && <div className="chat__chips">{m.chips.map((c) => <button key={c} onClick={() => onChip(c)}>{c}</button>)}</div>}
    </div>
  );
}

export default function ChatBot() {
  const { pathname } = useLocation();
  const { products } = useCatalog();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [view, setView] = useState("guide");
  const support = useSupport(user, open && view === "team");
  const [messages, setMessages] = useState([WELCOME]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const log = useRef(null);
  const input = useRef(null);

  // A phone would open its keyboard over the replies, so only a mouse user gets auto focus.
  const focusBox = () => { if (matchMedia("(hover: hover)").matches) input.current?.focus(); };

  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight, behavior: "smooth" }); }, [messages, busy, open, view]);
  useEffect(() => {
    if (!open) return;
    focusBox();
    const esc = (e) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open]);

  if (HELP_HIDDEN_ON.includes(pathname)) return null;

  const send = async (value) => {
    const said = value.trim();
    if (!said || busy) return;
    setText("");
    setBusy(true);
    // Old chips stop being offered once the conversation moves on.
    setMessages((list) => [...list.map((m) => ({ ...m, chips: undefined })), { from: "me", text: said }]);
    const [answer] = await Promise.all([
      reply(said, { products, user }).catch(() => ({ text: "I couldn't check that right now. Please try again in a moment." })),
      new Promise((r) => setTimeout(r, THINKING)),
    ]);
    setMessages((list) => [...list, { from: "bot", ...answer }]);
    setBusy(false);
    focusBox();
  };

  // On a phone the window covers the page, so following a link closes it.
  const leave = () => { if (matchMedia("(max-width: 560px)").matches) setOpen(false); };

  return (
    <>
      {!open && (
        <button className="chatfab" onClick={() => setOpen(true)} aria-label="Open chat help">
          <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z" /><path d="m8 13 3-4 2 2 1.5-2 2 4" /></svg>
          <span>Need help?</span>
          {support.unread > 0 && <i className="chatfab__dot" aria-label={`${support.unread} new from the team`}>{support.unread}</i>}
        </button>
      )}
      {open && (
        <section className="chat" role="dialog" aria-label="Shikhar guide chat">
          <header className="chat__head">
            <span className="chat__mark" aria-hidden="true">S</span>
            <span className="chat__who"><b>{view === "team" ? "Shikhar team" : "Shikhar guide"}</b><small>{view === "team" ? "We reply here" : "Answers right away"}</small></span>
            <button onClick={() => setOpen(false)} className="chat__close" aria-label="Close chat"><Close /></button>
          </header>
          <div className="chat__tabs">
            <button aria-pressed={view === "guide"} onClick={() => setView("guide")}>Guide</button>
            <button aria-pressed={view === "team"} onClick={() => setView("team")}>Team{support.unread > 0 && <i aria-hidden="true" />}</button>
          </div>
          {view === "team" ? <ChatTeam support={support} user={user} /> : <>
          <div className="chat__log" ref={log} role="log" aria-live="polite">
            {messages.map((m, i) => <Message key={i} m={m} onChip={send} onLeave={leave} onTeam={() => setView("team")} />)}
            {busy && <div className="chat__msg chat__msg--bot"><p className="chat__dots" aria-label="Typing"><i /><i /><i /></p></div>}
          </div>
          <form className="chat__bar" onSubmit={(e) => { e.preventDefault(); send(text); }}>
            <input ref={input} value={text} onChange={(e) => setText(e.target.value)} maxLength={300} placeholder="Ask about orders, sizes, gear…" aria-label="Your message" autoComplete="off" />
            <button disabled={!text.trim() || busy} aria-label="Send">
              <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
            </button>
          </form>
          </>}
        </section>
      )}
    </>
  );
}
