import { useEffect, useRef, useState } from "react";
import { useAuth } from "../state/auth";
import { useToast } from "../state/toast";

// Second sign-in step: the 6-digit code from the authenticator app, or a recovery code.
export default function MfaStep() {
  const { verifyMfa, cancelMfa } = useAuth();
  const toast = useToast();
  const [code, setCode] = useState("");
  const [recovery, setRecovery] = useState(false);
  const [err, setErr] = useState("");
  const [tries, setTries] = useState(0);
  const [busy, setBusy] = useState(false);
  const input = useRef(null);
  useEffect(() => { input.current?.focus(); }, [recovery]);

  const ready = recovery ? code.replace(/[^a-z0-9]/gi, "").length === 10 : code.length === 6;
  const submit = async (e) => {
    e?.preventDefault();
    if (!ready || busy) return;
    setBusy(true); setErr("");
    try {
      const { user, recoveryCodesLeft } = await verifyMfa(code);
      toast(`Welcome, ${user.firstName || user.name}.`);
      if (recovery) toast(`Recovery code used. ${recoveryCodesLeft} left. Make new ones in Admin › Security.`, recoveryCodesLeft < 3 ? "err" : undefined);
    } catch (x) {
      setErr(x.message); setTries((n) => n + 1); setCode("");
      if (x.data?.code === "mfa_expired") cancelMfa();
    } finally { setBusy(false); }
  };

  // Six digits fill in; the step submits itself on the last one.
  const onDigits = (e) => {
    const v = e.target.value.replace(/\D/g, "").slice(0, 6);
    setErr(""); setCode(v);
    if (v.length === 6 && !busy) setTimeout(() => e.target.form?.requestSubmit(), 0);
  };

  return (
    <div className="mfa">
      <div className="mfa__icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3 4 6v6c0 4.5 3.4 8.3 8 9 4.6-.7 8-4.5 8-9V6z" /><path d="m9 12 2 2 4-4" /></svg>
      </div>
      <h1 className="auth__title">Two-step check</h1>
      <p className="auth__sub">{recovery ? "Enter one of your recovery codes. Each works once." : "Open your authenticator app and enter the 6-digit code for Shikhar Outdoor."}</p>
      <form onSubmit={submit} noValidate>
        {recovery ? (
          <input ref={input} className="mfa__code mfa__code--text" value={code} onChange={(e) => { setErr(""); setCode(e.target.value.toUpperCase().slice(0, 11)); }}
            placeholder="ABCDE-FGHJK" autoComplete="off" spellCheck="false" aria-label="Recovery code" />
        ) : (
          <input ref={input} className="mfa__code" value={code} onChange={onDigits} inputMode="numeric" autoComplete="one-time-code"
            placeholder="000000" maxLength={6} aria-label="6-digit code" />
        )}
        {err && <p className="err auth__err" role="alert" key={tries}>{err}</p>}
        <button className="auth__submit" disabled={busy || !ready}>
          {busy ? "Checking…" : "Verify and sign in"}
          <span aria-hidden="true"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M4 12h15M13 6l6 6-6 6" /></svg></span>
        </button>
      </form>
      <div className="mfa__links">
        <button type="button" className="link" onClick={() => { setRecovery((v) => !v); setCode(""); setErr(""); }}>
          {recovery ? "Use the authenticator app instead" : "Lost your phone? Use a recovery code"}
        </button>
        <button type="button" className="link" onClick={cancelMfa}>Start over</button>
      </div>
    </div>
  );
}
