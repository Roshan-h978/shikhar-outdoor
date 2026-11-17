import { useState } from "react";
import { api } from "../api";
import { useCatalog } from "../state/catalog";
import { useToast } from "../state/toast";

const count = (n) => `${n} ${n === 1 ? "product" : "products"}`;

// One name in a list: shows it, or an inline rename box; plus rename/delete buttons.
function Item({ item, onRename, onDelete, children }) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(item.name);
  const [busy, setBusy] = useState(false);
  const save = async (e) => {
    e.preventDefault();
    if (name.trim() === item.name) return setEditing(false);
    setBusy(true);
    try { await onRename(item, name.trim()); setEditing(false); } finally { setBusy(false); }
  };
  return (
    <li className="cats__item">
      {editing ? (
        <form className="cats__row" onSubmit={save}>
          <input className="input" value={name} maxLength={60} autoFocus onChange={(e) => setName(e.target.value)} aria-label={`New name for ${item.name}`} />
          <div className="actions">
            <button className="btn btn--sm" disabled={busy || !name.trim()}>{busy ? "Saving…" : "Save"}</button>
            <button type="button" onClick={() => { setName(item.name); setEditing(false); }}>Cancel</button>
          </div>
        </form>
      ) : (
        <div className="cats__row">
          <span className="cats__name"><b>{item.name}</b><small>{count(item.products)}</small></span>
          <div className="actions">
            <button onClick={() => setEditing(true)}>Rename</button>
            <button className="danger" onClick={() => onDelete(item)} disabled={item.products > 0} title={item.products ? "Move its products elsewhere first" : undefined}>Delete</button>
          </div>
        </div>
      )}
      {children}
    </li>
  );
}

function AddForm({ placeholder, onAdd, label }) {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try { await onAdd(name.trim()); setName(""); } catch { /* toast shown by caller */ } finally { setBusy(false); }
  };
  return (
    <form className="cats__add" onSubmit={submit}>
      <input className="input" value={name} maxLength={60} placeholder={placeholder} onChange={(e) => setName(e.target.value)} aria-label={label} />
      <button className="btn btn--sm" disabled={busy || !name.trim()}>{busy ? "Adding…" : "Add"}</button>
    </form>
  );
}

// Admin > Categories: who it's for (Men, Women...), product types (Jackets...) and their sub-types.
export default function AdminCategories() {
  const { taxonomy, setTaxonomy, reload } = useCatalog();
  const toast = useToast();

  // Every call returns the fresh lists; products are reloaded too so renamed labels show everywhere.
  const run = async (call, done) => {
    try { setTaxonomy(await call()); reload(); if (done) toast(done); }
    catch (x) { toast(x.message, "err"); throw x; }
  };
  const confirmDelete = (what) => window.confirm(`Delete "${what}"? This can't be undone.`);

  return (
    <div className="cats">
      <section className="dash__card">
        <h2>Shop for</h2>
        <p className="muted">Who a product is for, shown as Men, Women and so on in the menu and filters.</p>
        <ul className="cats__list">
          {taxonomy.categories.map((c) => (
            <Item key={c.id} item={c}
              onRename={(it, name) => run(() => api.renameCategory(it.id, name), "Renamed.")}
              onDelete={(it) => confirmDelete(it.name) && run(() => api.deleteCategory(it.id), "Deleted.").catch(() => {})} />
          ))}
        </ul>
        <AddForm placeholder="For example Kids" label="New category name" onAdd={(name) => run(() => api.addCategory(name), `Added ${name}.`)} />
      </section>

      <section className="dash__card">
        <h2>Types and sub-types</h2>
        <p className="muted">What a product is, like Jackets, with optional sub-types like Down jackets. A type or sub-type in use can't be deleted: move its products first.</p>
        <ul className="cats__list">
          {taxonomy.sections.map((s) => (
            <Item key={s.id} item={s}
              onRename={(it, name) => run(() => api.renameSection(it.id, name), "Renamed.")}
              onDelete={(it) => confirmDelete(it.name) && run(() => api.deleteSection(it.id), "Deleted.").catch(() => {})}>
              <div className="cats__subs">
                {s.subSections.length > 0 && (
                  <ul className="cats__list">
                    {s.subSections.map((sub) => (
                      <Item key={sub.id} item={sub}
                        onRename={(it, name) => run(() => api.renameSubSection(it.id, name), "Renamed.")}
                        onDelete={(it) => confirmDelete(it.name) && run(() => api.deleteSubSection(it.id), "Deleted.").catch(() => {})} />
                    ))}
                  </ul>
                )}
                <AddForm placeholder={`Add a sub-type to ${s.name}`} label={`New sub-type for ${s.name}`} onAdd={(name) => run(() => api.addSubSection(s.id, name), `Added ${name}.`)} />
              </div>
            </Item>
          ))}
        </ul>
        <AddForm placeholder="New type, for example Gloves" label="New type name" onAdd={(name) => run(() => api.addSection(name), `Added ${name}.`)} />
      </section>
    </div>
  );
}
