import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "../api";

// Loads the product list once and shares it; admin edits call reload().
const Ctx = createContext(null);
export const useCatalog = () => useContext(Ctx);

export function CatalogProvider({ children }) {
  const [products, setProducts] = useState([]);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    setStatus((s) => (s === "error" ? "loading" : s));
    try {
      setProducts(await api.products());
      setStatus("ready");
      setError("");
    } catch (e) {
      setStatus("error");
      setError(e.message);
    }
  }, []);
  useEffect(() => { reload(); }, [reload]);
  return <Ctx.Provider value={{ products, status, error, reload }}>{children}</Ctx.Provider>;
}
