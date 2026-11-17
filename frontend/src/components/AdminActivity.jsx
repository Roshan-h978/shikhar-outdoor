import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

const FILTERS = [["", "Everything"], ["auth.", "Sign-ins"], ["account.", "Account changes"], ["admin.", "Admin changes"], ["admin_site.", "Django admin"]];
const when = (d) => new Date(d).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const describe = (details) => Object.entries(details || {})
  .map(([k, v]) => `${k.replace(/_/g, " ")}: ${Array.isArray(v) ? v.join(", ") : String(v)}`)
  .join(" · ");

// Read-only audit trail: sign-ins (including failed ones) and every admin change.
export default function AdminActivity() {
  const [filter, setFilter] = useState("");
  const [failedOnly, setFailedOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    setError("");
    api.auditLog({ action: filter, failed: failedOnly, page })
      .then(setData)
      .catch((e) => setError(e.message));
  }, [filter, failedOnly, page]);
  useEffect(() => { load(); }, [load]);

  return (
    <>
      <div className="toolbar">
        <label className="toolbar__filter">Show
          <select className="select select--sm" value={filter} onChange={(e) => { setFilter(e.target.value); setPage(1); }}>
            {FILTERS.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
          </select>
        </label>
        <label className="toolbar__filter">
          <input type="checkbox" checked={failedOnly} onChange={(e) => { setFailedOnly(e.target.checked); setPage(1); }} /> Failed only
        </label>
        <button className="btn" onClick={load}>Refresh</button>
      </div>
      {error && <p className="muted">{error}</p>}
      {data && data.results.length === 0 && <p className="muted">Nothing recorded yet.</p>}
      {data && data.results.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>When</th><th>Who</th><th>What</th><th>Target</th><th>IP</th></tr></thead>
            <tbody>
              {data.results.map((e) => (
                <tr key={e.id}>
                  <td>{when(e.createdAt)}</td>
                  <td>{e.actor || <span className="muted">anonymous</span>}</td>
                  <td><b>{e.action}</b>{!e.success && <span className="pill pill--bad"> failed</span>}{describe(e.details) && <><br /><span className="muted">{describe(e.details)}</span></>}</td>
                  <td>{e.target || "—"}</td>
                  <td>{e.ip || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && (data.previous || data.next) && (
        <div className="toolbar">
          <button className="btn" disabled={!data.previous} onClick={() => setPage((p) => p - 1)}>Newer</button>
          <span className="muted">Page {page}</span>
          <button className="btn" disabled={!data.next} onClick={() => setPage((p) => p + 1)}>Older</button>
        </div>
      )}
    </>
  );
}
