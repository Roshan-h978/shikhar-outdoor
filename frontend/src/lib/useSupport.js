import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

const FAST = 8000;  // the customer is looking at the conversation
const SLOW = 30000; // only watching for a reply to badge

// Each account gets its own key, so signing out on a shared computer hides the conversation.
const keyFor = (user) => `so_support_${user?.id ?? "guest"}`;
const read = (key) => { try { return localStorage.getItem(key); } catch { return null; } };
const write = (key, value) => {
  try { if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, value); } catch { /* storage blocked */ }
};

export function useSupport(user, watching) {
  const key = keyFor(user);
  const [token, setToken] = useState(() => read(key));
  const [messages, setMessages] = useState([]);
  const [seen, setSeen] = useState(() => Number(read(`${key}_seen`)) || 0);

  const forget = useCallback(() => { write(key, null); write(`${key}_seen`, null); setToken(null); setMessages([]); setSeen(0); }, [key]);

  useEffect(() => { setToken(read(key)); setMessages([]); setSeen(Number(read(`${key}_seen`)) || 0); }, [key]);

  useEffect(() => {
    if (!token) return undefined;
    // An answer that lands after signing in or out belongs to the old account, so it's dropped.
    let live = true;
    const sync = () => {
      if (document.hidden) return;
      api.supportThread(token)
        .then((t) => { if (live) setMessages(t.messages); })
        .catch((e) => { if (live && e.status === 404) forget(); });
    };
    sync();
    const timer = setInterval(sync, watching ? FAST : SLOW);
    return () => { live = false; clearInterval(timer); };
  }, [token, watching, forget]);

  const replies = messages.filter((m) => m.fromAdmin).length;
  useEffect(() => {
    if (watching && replies > seen) { setSeen(replies); write(`${key}_seen`, String(replies)); }
  }, [watching, replies, seen, key]);

  const send = async (fields) => {
    try {
      const thread = await api.supportSend({ ...fields, token: token || undefined });
      write(key, thread.token);
      setToken(thread.token);
      setMessages(thread.messages);
    } catch (e) {
      if (e.status === 404) forget();
      throw e;
    }
  };

  return { token, messages, send, unread: Math.max(0, replies - seen) };
}
