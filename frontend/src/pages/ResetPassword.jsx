import { useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../state/auth";
import "../styles/login.css";

const VALID_EMAIL = /\S+@\S+\.\S+/;

// /forgot-password asks for the email; the emailed link opens /reset-password?uid=…&token=…
export default function ResetPassword() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const uid = params.get("uid");
  const token = params.get("token");
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [show, setShow] = useState(false);
  const [err, setErr] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/account" replace />;
  const choosing = Boolean(uid && token);

  const submit = async (e) => {
    e.preventDefault(); setErr("");
    if (choosing) {
      if (pw.length < 8) return setErr("Use at least 8 characters for your password.");
      if (pw !== pw2) return setErr("The two passwords don't match.");
    } else if (!VALID_EMAIL.test(email)) return setErr("Enter a valid email address.");
    setBusy(true);
    try {
      setDone(choosing ? await api.confirmPasswordReset(uid, token, pw) : await api.requestPasswordReset(email.trim()));
      setPw(""); setPw2("");
    } catch (x) { setErr(x.message); } finally { setBusy(false); }
  };

  return (
    <div className="auth auth--single">
      <section className="auth__panel">
        <div className="auth__card">
          <div className="auth__intro">
            <h1 className="auth__title">{choosing ? "Choose a new password" : "Reset your password"}</h1>
            <p className="auth__sub">{choosing ? "This signs you out everywhere else." : "Enter the email you signed up with and we'll send you a link."}</p>
          </div>
          {done ? (
            <>
              <p className="auth__done" role="status">{done}</p>
              <Link className="auth__submit" to="/login">Go to sign in</Link>
            </>
          ) : (
            <form onSubmit={submit} noValidate>
              {choosing ? (
                <>
                  <label className="ffield">
                    <input type={show ? "text" : "password"} placeholder=" " value={pw} onChange={(e) => { setErr(""); setPw(e.target.value); }} autoComplete="new-password" />
                    <span className="ffield__label">New password</span>
                    <button type="button" className="pw__toggle" onClick={() => setShow((v) => !v)} aria-pressed={show}>{show ? "Hide" : "Show"}</button>
                  </label>
                  <label className="ffield">
                    <input type={show ? "text" : "password"} placeholder=" " value={pw2} onChange={(e) => { setErr(""); setPw2(e.target.value); }} autoComplete="new-password" />
                    <span className="ffield__label">Type it again</span>
                  </label>
                </>
              ) : (
                <label className="ffield">
                  <input type="email" placeholder=" " value={email} onChange={(e) => { setErr(""); setEmail(e.target.value); }} autoComplete="email" />
                  <span className="ffield__label">Email</span>
                </label>
              )}
              {err && <p className="err auth__err" role="alert">{err}</p>}
              <button className="auth__submit" disabled={busy}>{busy ? "Please wait…" : choosing ? "Save new password" : "Send reset link"}</button>
            </form>
          )}
          <p className="auth__legal"><Link className="link" to="/login">Back to sign in</Link></p>
        </div>
      </section>
    </div>
  );
}
