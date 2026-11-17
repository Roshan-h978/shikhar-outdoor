import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useToast } from "../state/toast";
import { date } from "../lib/format";

const MAX_PHOTO = 5 * 1024 * 1024;
const BLANK = { title: "", excerpt: "", content: "", published: false, cover: null };

function BlogEditor({ post, onClose, onSaved }) {
  const toast = useToast();
  const [f, setF] = useState(post || BLANK);
  const [file, setFile] = useState(null);
  const [removeCover, setRemoveCover] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setF((s) => ({ ...s, [k]: e.target.value }));

  const save = async (e) => {
    e.preventDefault(); setErr("");
    if (f.title.trim().length < 3) return setErr("Give the story a title.");
    if (!f.content.trim()) return setErr("Write the story first.");
    if (file && file.size > MAX_PHOTO) return setErr("The cover photo is over 5 MB. Use a smaller one.");
    setBusy(true);
    try { await api.saveBlogPost({ ...f, title: f.title.trim() }, file, removeCover); toast(f.published ? "Story published." : "Draft saved."); onSaved(); }
    catch (x) { setErr(x.message); } finally { setBusy(false); }
  };

  return (
    <div className="modal" role="dialog" aria-modal="true" aria-label={post ? "Edit story" : "New story"} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <form className="modal__box" onSubmit={save} noValidate>
        <h2>{post ? "Edit story" : "New story"}</h2>
        <label className="field"><span>Title</span><input className="input" value={f.title} onChange={set("title")} maxLength={160} /></label>
        <label className="field"><span>Short summary</span><textarea className="textarea" rows={2} value={f.excerpt} onChange={set("excerpt")} maxLength={300} /></label>
        <label className="field"><span>Story</span><textarea className="textarea admin-blog__body" value={f.content} onChange={set("content")} /><small>Leave a blank line between paragraphs. Start a line with ## to make a heading.</small></label>
        <div className="field"><span>Cover photo</span>
          {f.cover && !file && !removeCover && <img className="admin-blog__cover" src={f.cover} alt="" />}
          <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => { setFile(e.target.files[0] || null); setRemoveCover(false); }} />
          {f.cover && !file && <label className="fine"><input type="checkbox" checked={removeCover} onChange={(e) => setRemoveCover(e.target.checked)} /> Remove the current cover</label>}
        </div>
        <label className="fine admin-blog__publish"><input type="checkbox" checked={f.published} onChange={(e) => setF((s) => ({ ...s, published: e.target.checked }))} /> Publish on the website</label>
        {err && <p className="err" role="alert">{err}</p>}
        <div className="modal__foot">
          <button type="button" className="btn btn--ghost" onClick={onClose}>Cancel</button>
          <button className="btn" disabled={busy}>{busy ? "Saving…" : "Save story"}</button>
        </div>
      </form>
    </div>
  );
}

export default function AdminBlog() {
  const toast = useToast();
  const [posts, setPosts] = useState(null);
  const [editing, setEditing] = useState(null); // post | "new"
  const load = useCallback(() => api.blogPosts({ all: true }).then(setPosts).catch((x) => { setPosts([]); toast(x.message, "err"); }), [toast]);
  useEffect(() => { load(); }, [load]);

  const remove = async (p) => {
    if (!window.confirm(`Delete the story "${p.title}"? This can't be undone.`)) return;
    try { await api.deleteBlogPost(p.slug); toast("Story deleted."); load(); } catch (x) { toast(x.message, "err"); }
  };

  if (!posts) return <div className="skeleton dash__loading" />;
  return (
    <>
      <div className="toolbar toolbar--end"><button className="btn" onClick={() => setEditing("new")}>New story</button></div>
      {posts.length === 0 ? <div className="dash__empty">No stories yet. Write your first one.</div> : (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Title</th><th>Date</th><th>Status</th><th></th></tr></thead>
            <tbody>
              {posts.map((p) => (
                <tr key={p.id}>
                  <td><b>{p.title}</b></td>
                  <td>{date(p.date)}</td>
                  <td>{p.published ? <span className="pill pill--ok">Published</span> : <span className="pill">Draft</span>}</td>
                  <td><div className="actions"><Link to={`/blog/${p.slug}`} target="_blank" rel="noreferrer">View</Link><button onClick={() => setEditing(p)}>Edit</button><button className="danger" onClick={() => remove(p)}>Delete</button></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editing && <BlogEditor post={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load(); }} />}
    </>
  );
}
