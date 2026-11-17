import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../state/auth";
import { useToast } from "../state/toast";

const group = (s) => s.replace(/(.{4})/g, "$1 ").trim();

function saveCodes(codes) {
  const text = [
    "Shikhar Outdoor admin: recovery codes",
    "Each code works once, if you can't use your authenticator app.",
    "Keep them somewhere safe and private.",
    "",
    ...codes,
    "",
  ].join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  a.download = "shikhar-recovery-codes.txt";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// Shown once, right after they're made.
function RecoveryCodes({ codes, onDone }) {
  const toast = useToast();
  const [saved, setSaved] = useState(false);
  return (
    <div className="tstep__codes">
      <h3>Save your recovery codes</h3>
      <p className="muted">If you lose your phone, each code lets you sign in once. They won't be shown again.</p>
      <ol>{codes.map((c) => <li key={c}><code>{c}</code></li>)}</ol>
      <div className="tstep__row">
        <button className="btn" onClick={() => { saveCodes(codes); setSaved(true); }}>Download as a file</button>
        <button className="btn btn--line" onClick={() => navigator.clipboard?.writeText(codes.join("\n")).then(() => { setSaved(true); toast("Codes copied."); }, () => toast("Couldn't copy. Use Download.", "err"))}>Copy</button>
      </div>
      <label className="tstep__check"><input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} /> I've saved these codes somewhere safe</label>
      <button className="btn" disabled={!saved} onClick={onDone}>Done</button>
    </div>
  );
}

function CodeForm({ label, button, danger, onSubmit, allowRecovery }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const ok = /^\d{6}$/.test(code) || (allowRecovery && code.replace(/[^a-z0-9]/gi, "").length === 10);
  return (
    <form className="tstep__form" onSubmit={async (e) => {
      e.preventDefault(); if (!ok) return;
      setBusy(true); setErr("");
      try { await onSubmit(code.trim()); setCode(""); } catch (x) { setErr(x.message); } finally { setBusy(false); }
    }}>
      <label className="field"><span>{label}</span>
        <input className="input tstep__input" value={code} onChange={(e) => { setErr(""); setCode(allowRecovery ? e.target.value.slice(0, 11) : e.target.value.replace(/\D/g, "").slice(0, 6)); }}
          inputMode={allowRecovery ? "text" : "numeric"} autoComplete="one-time-code" placeholder="123456" />
      </label>
      {err && <p className="err" role="alert">{err}</p>}
      <button className={`btn ${danger ? "btn--danger" : ""}`} disabled={!ok || busy}>{busy ? "Checking…" : button}</button>
    </form>
  );
}

// Admin › Security: two-step sign-in with an authenticator app.
export default function AdminSecurity({ gate = false }) {
  const { user, setSessionUser } = useAuth();
  const toast = useToast();
  const [status, setStatus] = useState(null);
  const [setup, setSetup] = useState(null); // { secret, qr }
  const [codes, setCodes] = useState(null); // freshly made recovery codes
  const [mode, setMode] = useState(null); // "codes" | "off"
  const [err, setErr] = useState("");

  const refresh = () => api.mfaStatus().then(setStatus).catch((x) => setErr(x.message));
  useEffect(() => { refresh(); }, [user?.mfaEnabled]);

  const start = async () => {
    setErr("");
    try { setSetup(await api.mfaSetup()); } catch (x) { setErr(x.message); }
  };
  const enable = async (code) => {
    const r = await api.mfaEnable(code);
    setSetup(null); setCodes(r.recoveryCodes); setPendingUser(r.user);
    toast("Two-step sign-in is on.");
  };
  // Keep showing the codes until they're saved; then let the admin panel open.
  const [pendingUser, setPendingUser] = useState(null);
  const finishCodes = () => { setCodes(null); setMode(null); if (pendingUser) { setSessionUser(pendingUser); setPendingUser(null); } refresh(); };

  if (codes) return <div className="tstep"><section className="dash__card"><RecoveryCodes codes={codes} onDone={finishCodes} /></section></div>;
  if (!status) return err ? <p className="err">{err}</p> : <div className="skeleton dash__loading" />;

  return (
    <div className="tstep">
      {gate && (
        <div className="tstep__gate">
          <b>One more step to open the admin panel</b>
          <span>To keep the shop safe, every admin signs in with a code from their phone as well as Google or a password. It takes about two minutes.</span>
        </div>
      )}

      <section className="dash__card">
        <div className="tstep__head">
          <div>
            <h2>Two-step sign-in</h2>
            <p className="muted">After Google or your password, you also enter a 6-digit code from an authenticator app on your phone. Someone with your password alone can't get in.</p>
          </div>
          <span className={`pill ${status.enabled ? "pill--ok" : "pill--bad"}`}>{status.enabled ? "On" : "Off"}</span>
        </div>

        {!status.enabled && !setup && (
          <>
            <ol className="tstep__steps">
              <li>Install a free authenticator app: <b>Google Authenticator</b>, <b>Microsoft Authenticator</b> or <b>Authy</b>.</li>
              <li>Scan the QR code it shows next.</li>
              <li>Type the 6-digit code from the app to confirm.</li>
            </ol>
            <button className="btn" onClick={start}>Set up two-step sign-in</button>
          </>
        )}

        {!status.enabled && setup && (
          <div className="tstep__setup">
            <figure className="tstep__qr"><img src={setup.qr} alt="QR code to add Shikhar Outdoor to your authenticator app" width="200" height="200" /></figure>
            <div className="tstep__setupText">
              <p><b>1.</b> In your authenticator app, tap <b>+</b> and scan this code.</p>
              <p className="muted">Can't scan? Choose “enter a setup key” and type:</p>
              <code className="tstep__secret">{group(setup.secret)}</code>
              <p><b>2.</b> Enter the 6-digit code the app shows for Shikhar Outdoor.</p>
              <CodeForm label="Code from the app" button="Turn on two-step sign-in" onSubmit={enable} />
              <button type="button" className="link" onClick={() => setSetup(null)}>Cancel</button>
            </div>
          </div>
        )}

        {status.enabled && (
          <>
            <ul className="tstep__facts">
              <li><span>Signed in as</span><b>{user.email}</b></li>
              <li><span>Recovery codes left</span><b className={status.recovery_codes_left < 3 ? "tstep__low" : ""}>{status.recovery_codes_left} of 8</b></li>
            </ul>
            {!mode && (
              <div className="tstep__row">
                <button className="btn btn--line" onClick={() => setMode("codes")}>Make new recovery codes</button>
                <button className="btn btn--line tstep__danger" onClick={() => setMode("off")}>Turn off or move to a new phone</button>
              </div>
            )}
            {mode === "codes" && (
              <>
                <p className="muted">Your old recovery codes stop working. Confirm with a code from your app.</p>
                <CodeForm label="Code from the app" button="Make new codes" onSubmit={async (c) => { setCodes(await api.mfaRecoveryCodes(c)); }} />
                <button type="button" className="link" onClick={() => setMode(null)}>Cancel</button>
              </>
            )}
            {mode === "off" && (
              <>
                <p className="muted">{status.required
                  ? "Admins must use two-step sign-in, so you'll set it up again straight away. Use this to move to a new phone."
                  : "Two-step sign-in will be switched off for your account."}</p>
                <CodeForm label="Code from the app, or a recovery code" button="Turn off" danger allowRecovery
                  onSubmit={async (c) => { const u = await api.mfaDisable(c); setMode(null); setSessionUser(u); toast("Two-step sign-in is off."); refresh(); }} />
                <button type="button" className="link" onClick={() => setMode(null)}>Cancel</button>
              </>
            )}
          </>
        )}
        {err && <p className="err" role="alert">{err}</p>}
      </section>
    </div>
  );
}
