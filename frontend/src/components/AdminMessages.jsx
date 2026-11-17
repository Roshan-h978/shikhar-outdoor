import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { date } from "../lib/format";
import { useToast } from "../state/toast";

const QUICK = ["Thanks for your message. We're checking this now.", "Yes, this is in stock.", "Your order is on its way."];
const contactHref = (c) => (c.includes("@") ? `mailto:${c}` : `tel:${c.replace(/[^\d+]/g, "")}`);

// Customer conversations. The Enter key sends, so a reply takes one line and one key.
export default function AdminMessages({ threads, reload }) {
  const toast = useToast();
  const [openId, setOpenId] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const log = useRef(null);
  const box = useRef(null);
  const thread = threads.find((t) => t.id === openId);

  useEffect(() => { if (thread?.unread) api.adminSupportRead(thread.id).then(reload).catch(() => {}); }, [thread?.id, thread?.unread, reload]);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [thread?.id, thread?.messages.length]);

  const send = async () => {
    if (!text.trim() || busy) return;
    setBusy(true);
    try { await api.adminSupportReply(thread.id, text.trim()); setText(""); await reload(); }
    catch (x) { toast(x.message, "err"); } finally { setBusy(false); box.current?.focus(); }
  };

  const remove = async () => {
    if (!window.confirm(`Delete this conversation with ${thread.name}? It can't be brought back.`)) return;
    try { await api.adminSupportDelete(thread.id); setOpenId(null); await reload(); toast("Conversation deleted."); }
    catch (x) { toast(x.message, "err"); }
  };

  if (!threads.length) return <p className="dash__empty">No customer messages yet. When someone writes from the chat, it shows up here.</p>;

  return (
    <div className={`msgs ${thread ? "msgs--open" : ""}`}>
      <ul className="msgs__list">
        {threads.map((t) => (
          <li key={t.id}>
            <button aria-current={t.id === openId ? "true" : undefined} onClick={() => { setOpenId(t.id); setText(""); }}>
              <span><b>{t.name}</b><small>{date(t.updatedAt)}</small></span>
              <span className="msgs__last">{t.messages.at(-1)?.text}</span>
              {t.unread && <i aria-label="New message" />}
            </button>
          </li>
        ))}
      </ul>
      {thread ? (
        <section className="msgs__thread" aria-label={`Conversation with ${thread.name}`}>
          <header>
            <button className="msgs__back" onClick={() => setOpenId(null)}>Back</button>
            <span><b>{thread.name}</b><a href={contactHref(thread.contact)}>{thread.contact}</a></span>
            <button className="msgs__del" onClick={remove}>Delete</button>
          </header>
          <div className="msgs__log" ref={log}>
            {thread.messages.map((m) => <p key={m.id} className={m.fromAdmin ? "msgs__me" : ""}>{m.text}<small>{date(m.createdAt)}</small></p>)}
          </div>
          <div className="msgs__quick">{QUICK.map((q) => <button key={q} onClick={() => { setText(q); box.current?.focus(); }}>{q}</button>)}</div>
          <form className="msgs__bar" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <textarea ref={box} rows={2} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} placeholder="Write a reply. Press Enter to send." aria-label="Your reply"
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
            <button className="btn" disabled={!text.trim() || busy}>{busy ? "Sending…" : "Reply"}</button>
          </form>
        </section>
      ) : <p className="msgs__pick">Pick a conversation to read and reply.</p>}
    </div>
  );
}
