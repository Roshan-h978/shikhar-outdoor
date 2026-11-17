import { useEffect, useState } from "react";
import ShopTheLook from "../components/ShopTheLook";
import { useCatalog } from "../state/catalog";
import { api } from "../api";

export default function Looks() {
  const { products, status } = useCatalog();
  const [looks, setLooks] = useState(null);
  useEffect(() => { api.looks().then(setLooks).catch(() => setLooks([])); }, []);
  return (
    <div className="page">
      <div className="wrap">
        <h1>Shop the look</h1>
        <p className="lead">Full outfits put together for real days on the trail. Add a whole look in one go, then pick your sizes in your pack.</p>
        {looks === null || status === "loading" ? <div className="skeleton" style={{ height: 480 }} /> :
          looks.length === 0 ? <div className="empty"><strong>No looks yet</strong><span>Looks created in the admin panel appear here.</span></div> :
            <div style={{ display: "grid", gap: 32 }}>{looks.map((l) => <ShopTheLook key={l.id} look={l} products={products} />)}</div>}
      </div>
    </div>
  );
}
