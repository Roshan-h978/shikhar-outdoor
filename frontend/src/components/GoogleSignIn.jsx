import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { googleEnabled, loadGoogle, setGoogleHandler } from "../lib/google";
import { useAuth } from "../state/auth";
import { useToast } from "../state/toast";

const GLogo = () => (
  <svg viewBox="0 0 48 48" width="20" height="20" aria-hidden="true">
    <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z" />
    <path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z" />
    <path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-7.9l-6.5 5C9.5 39.6 16.2 44 24 44z" />
    <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z" />
  </svg>
);

// Routes Google credentials to the auth state.
function useGoogleCredential() {
  const { google } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  useEffect(() => {
    setGoogleHandler(async (credential) => {
      try {
        const r = await google(credential);
        if (r.needsCode) { if (pathname !== "/login") navigate("/login"); return; }
        toast(`Signed in as ${r.email}.`);
      } catch (e) { toast(e.message, "err"); }
    });
  }, [google, toast, navigate, pathname]);
}

// The official Google button (required by Google's branding rules when live).
// Before a client ID is configured, a look-alike button explains what's missing.
export default function GoogleSignIn({ text = "continue_with" }) {
  const box = useRef(null);
  const toast = useToast();
  const [state, setState] = useState(googleEnabled ? "loading" : "off");
  useGoogleCredential();

  useEffect(() => {
    if (!googleEnabled) return;
    let alive = true;
    const draw = () => {
      if (!box.current || !window.google) return;
      const width = Math.max(220, Math.min(400, Math.round(box.current.parentElement.clientWidth)));
      box.current.innerHTML = "";
      window.google.accounts.id.renderButton(box.current, { type: "standard", theme: "outline", size: "large", shape: "pill", text, logo_alignment: "left", width, locale: "en" }); // the shop is in English
    };
    loadGoogle().then(() => { if (alive) { setState("ready"); draw(); } }).catch(() => alive && setState("error"));
    const ro = new ResizeObserver(() => draw());
    if (box.current?.parentElement) ro.observe(box.current.parentElement);
    return () => { alive = false; ro.disconnect(); };
  }, [text]);

  if (state === "off" || state === "error") {
    return (
      <button type="button" className="gbtn" onClick={() => toast(state === "error" ? "Couldn't load Google sign-in. Check your connection and try again." : "Google sign-in switches on once the shop is connected to its server with a Google client ID.", "err")}>
        <GLogo /> Continue with Google
      </button>
    );
  }
  return <div className="gbox"><div ref={box} className="gbox__slot" />{state === "loading" && <span className="gbtn gbtn--ghost"><GLogo /> Loading Google…</span>}</div>;
}

// One Tap prompt for signed-out visitors (home page only).
export function GoogleOneTap() {
  const { user, ready } = useAuth();
  useGoogleCredential();
  useEffect(() => {
    if (!googleEnabled || !ready || user) return;
    const t = setTimeout(() => { loadGoogle().then((g) => g.accounts.id.prompt()).catch(() => {}); }, 1500);
    return () => { clearTimeout(t); window.google?.accounts?.id?.cancel(); };
  }, [user, ready]);
  return null;
}
