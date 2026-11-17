import { useEffect, useRef, useState } from "react";

const SendIcon = () => <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>;

// The Team tab of the chat: real messages to and from the shop's admin dashboard.
export default function ChatTeam({ support, user }) {
  const { token, messages, send } = support;
  const [f, setF] = useState({ name: "", contact: "", text: "" });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const log = useRef(null);
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }));

  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [messages]);

  const submit = async (e) => {
    e.preventDefault();
    if (!f.text.trim() || busy) return;
    setBusy(true); setErr("");
    try {
      await send(token || user ? { text: f.text } : f);
      setF((s) => ({ ...s, text: "" }));
    } catch (x) { setErr(x.message); } finally { setBusy(false); }
  };

  if (!token && !user) {
    return (
      <form className="chat__form" onSubmit={submit}>
        <p>Send the team a message. We'll reply right here, and we can also reach you on the contact you give.</p>
        <input value={f.name} onChange={set("name")} maxLength={80} placeholder="Your name" aria-label="Your name" autoComplete="name" required />
        <input value={f.contact} onChange={set("contact")} maxLength={120} placeholder="Phone or email" aria-label="Phone or email" required />
        <textarea value={f.text} onChange={set("text")} maxLength={1000} rows={4} placeholder="How can we help?" aria-label="Your message" required />
        {err && <p className="chat__err" role="alert">{err}</p>}
        <button className="btn btn--block" disabled={busy}>{busy ? "Sending…" : "Send message"}</button>
      </form>
    );
  }

  return (
    <>
      <div className="chat__log" ref={log} role="log" aria-live="polite">
        <div className="chat__msg chat__msg--bot"><p>{messages.length ? "This is your conversation with the Shikhar team. Replies appear here." : "Send the team a message. We'll reply right here."}</p></div>
        {messages.map((m) => <div key={m.id} className={`chat__msg chat__msg--${m.fromAdmin ? "bot" : "me"}`}>{m.fromAdmin && <small>Shikhar team</small>}<p>{m.text}</p></div>)}
      </div>
      {err && <p className="chat__err chat__err--bar" role="alert">{err}</p>}
      <form className="chat__bar" onSubmit={submit}>
        <input value={f.text} onChange={set("text")} maxLength={1000} placeholder="Message the team…" aria-label="Your message" autoComplete="off" />
        <button disabled={!f.text.trim() || busy} aria-label="Send"><SendIcon /></button>
      </form>
    </>
  );
}
