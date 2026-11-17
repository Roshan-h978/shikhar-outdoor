import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "../api";

// Loads the product list and the category lists once and shares them;
// admin edits call reload() / setTaxonomy().
const Ctx = createContext(null);
export const useCatalog = () => useContext(Ctx);

const EMPTY_TAXONOMY = { categories: [], sections: [] };

export function CatalogProvider({ children }) {
  const [products, setProducts] = useState([]);
  const [taxonomy, setTaxonomy] = useState(EMPTY_TAXONOMY);
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const reload = useCallback(async () => {
    setStatus((s) => (s === "error" ? "loading" : s));
    try {
      const [list, tax] = await Promise.all([api.products(), api.taxonomy().catch(() => null)]);
      setProducts(list);
      if (tax) setTaxonomy(tax);
      setStatus("ready");
      setError("");
    } catch (e) {
      setStatus("error");
      setError(e.message);
    }
  }, []);
  useEffect(() => { reload(); }, [reload]);
  return <Ctx.Provider value={{ products, taxonomy, setTaxonomy, status, error, reload }}>{children}</Ctx.Provider>;
}
