import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../state/auth";
import { useToast } from "../state/toast";
import GoogleSignIn from "../components/GoogleSignIn";
import MfaStep from "../components/MfaStep";
import HeroGeometry from "../components/HeroGeometry";
import "../styles/login.css";

const PERKS = ["Track every order", "Check out faster", "Keep your favourites"];
const VALID_EMAIL = /\S+@\S+\.\S+/;

// Same-site paths only. "//host" and "/\host" leave the site, and browsers strip tabs and
// newlines from URLs, which would turn "/<tab>/host" into "//host" after this check.
const safeNext = (next) => (next && /^\/(?![\\/])/.test(next) && !/[\u0000-\u001f]/.test(next) ? next : "/account");

// Length and variety, shown as 0 to 3 bars. A hint for the customer; the server has the real rules.
function strength(pw) {
  if (pw.length < 8) return pw ? 1 : 0;
  return pw.length >= 12 && /\d/.test(pw) && /[a-zA-Z]/.test(pw) ? 3 : 2;
}

// A label that sits in the field and floats up on focus or once there is text.
function Field({ label, children }) {
  return <label className="ffield">{children}<span className="ffield__label">{label}</span></label>;
}

export default function Login() {
  const { user, login, register, mfa } = useAuth();
  const toast = useToast();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [tab, setTab] = useState(params.get("mode") === "signup" ? "up" : "in");
  const [f, setF] = useState({ email: "", password: "", firstName: "", lastName: "" });
  const [show, setShow] = useState(false);
  const [err, setErr] = useState("");
  const [tries, setTries] = useState(0);
  const [busy, setBusy] = useState(false);
  const art = useRef(null);

  // The line drawing leans towards the pointer.
  useEffect(() => {
    const el = art.current;
    if (!el || !matchMedia("(hover: hover) and (prefers-reduced-motion: no-preference)").matches) return;
    const move = (e) => {
      const r = el.getBoundingClientRect();
      el.style.setProperty("--px", ((e.clientX - r.left) / r.width - 0.5).toFixed(3));
      el.style.setProperty("--py", ((e.clientY - r.top) / r.height - 0.5).toFixed(3));
    };
    el.addEventListener("pointermove", move);
    return () => el.removeEventListener("pointermove", move);
  }, [user]);

  // Signing in sets `user`, so this one redirect covers the form and Google alike.
  if (user) return <Navigate to={user.isAdmin && next === "/account" ? "/admin" : next} replace />;

  const set = (k) => (e) => { setErr(""); setF((s) => ({ ...s, [k]: e.target.value })); };
  const pick = (mode) => { setTab(mode); setErr(""); };
  const fail = (message) => { setErr(message); setTries((n) => n + 1); };
  const submit = async (e) => {
    e.preventDefault(); setErr("");
    if (!VALID_EMAIL.test(f.email)) return fail("Enter a valid email address.");
    if (tab === "up" && f.password.length < 8) return fail("Use at least 8 characters for your password.");
    if (!f.password) return fail("Enter your password.");
    setBusy(true);
    try {
      const u = tab === "in" ? await login(f.email, f.password) : await register(f);
      if (!u.needsCode) toast(`Welcome, ${u.firstName || u.name}.`);
      setF((s) => ({ ...s, password: "" })); // never keep a password around after it's used
    }
    catch (x) { fail(x.message); } finally { setBusy(false); }
  };
  const level = strength(f.password);

  return (
    <div className="auth">
      <aside className="auth__art" ref={art}>
        <HeroGeometry />
        <div className="auth__pitch">
          <p className="auth__brand"><span>Shikhar</span> <span>Outdoor</span></p>
          <ul>{PERKS.map((p) => <li key={p}>{p}</li>)}</ul>
        </div>
      </aside>

      <section className="auth__panel">
        {mfa ? <div className="auth__card"><MfaStep /></div> : (
        <div className="auth__card">
          <div className="auth__toggle" data-mode={tab} role="group" aria-label="Sign in or create an account">
            <button type="button" aria-pressed={tab === "in"} onClick={() => pick("in")}>Sign in</button>
            <button type="button" aria-pressed={tab === "up"} onClick={() => pick("up")}>Create account</button>
          </div>

          <div className="auth__intro" key={tab}>
            <h1 className="auth__title">{tab === "in" ? "Welcome back" : "Join Shikhar"}</h1>
            <p className="auth__sub">{tab === "in" ? "Sign in to track orders and check out faster." : "One account for orders, addresses and trail reports."}</p>
          </div>

          <GoogleSignIn text={tab === "in" ? "signin_with" : "signup_with"} />

          <div className="divider">or use your email</div>

          <form onSubmit={submit} noValidate>
            {tab === "up" && (
              <div className="auth__names">
                <Field label="First name"><input id="fn" placeholder=" " value={f.firstName} onChange={set("firstName")} autoComplete="given-name" /></Field>
                <Field label="Last name"><input id="ln" placeholder=" " value={f.lastName} onChange={set("lastName")} autoComplete="family-name" /></Field>
              </div>
            )}
            <Field label="Email">
              <input id="em" type="email" placeholder=" " value={f.email} onChange={set("email")} autoComplete="email" />
              {VALID_EMAIL.test(f.email) && <svg className="ffield__ok" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m5 13 4 4L19 7" /></svg>}
            </Field>
            <Field label="Password">
              <input id="pw" type={show ? "text" : "password"} placeholder=" " value={f.password} onChange={set("password")} autoComplete={tab === "in" ? "current-password" : "new-password"} />
              <button type="button" className="pw__toggle" onClick={() => setShow((v) => !v)} aria-pressed={show}>{show ? "Hide" : "Show"}</button>
            </Field>
            {tab === "in" && <p className="auth__forgot"><Link className="link" to="/forgot-password">Forgot password?</Link></p>}
            {tab === "up" && (
              <div className="auth__meter" data-level={level} aria-hidden="true"><i /><i /><i /><span>{["At least 8 characters", "Too short", "Good", "Strong"][level]}</span></div>
            )}
            {err && <p className="err auth__err" role="alert" key={tries}>{err}</p>}
            <button className="auth__submit" disabled={busy}>
              {busy ? "Please wait…" : tab === "in" ? "Sign in" : "Create account"}
              <span aria-hidden="true"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M4 12h15M13 6l6 6-6 6" /></svg></span>
            </button>
          </form>

          <p className="auth__legal">By continuing you agree to our <Link className="link" to="/help/terms">terms and privacy policy</Link>.</p>
        </div>
        )}
      </section>
    </div>
  );
}
