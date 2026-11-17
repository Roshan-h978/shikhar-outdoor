import { createContext, useCallback, useContext, useEffect, useState } from "react";

const KEY = "so_favourites";
const Ctx = createContext(null);
export const useWishlist = () => useContext(Ctx);
const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch { return []; } };

export function WishlistProvider({ children }) {
  const [ids, setIds] = useState(read);
  useEffect(() => { try { localStorage.setItem(KEY, JSON.stringify(ids)); } catch { /* noop */ } }, [ids]);
  const toggle = useCallback((id) => setIds((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id])), []);
  const has = useCallback((id) => ids.includes(id), [ids]);
  return <Ctx.Provider value={{ toggle, has }}>{children}</Ctx.Provider>;
}
