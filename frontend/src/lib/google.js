// Google Identity Services: one loader and one initialise call shared by the
// sign-in button and One Tap. The credential (an ID token) is sent to the API,
// which verifies it against GOOGLE_CLIENT_ID.
import { GOOGLE_CLIENT_ID } from "./config";

export const googleEnabled = !!GOOGLE_CLIENT_ID;

let loading = null;
let handler = () => {};
let ready = false;

export function setGoogleHandler(fn) { handler = fn; }

export function loadGoogle() {
  if (!googleEnabled) return Promise.reject(new Error("Google sign-in is not configured"));
  if (ready) return Promise.resolve(window.google);
  loading ||= new Promise((resolve, reject) => {
    const done = () => {
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: (res) => handler(res.credential),
        auto_select: false,
        cancel_on_tap_outside: true,
        itp_support: true,
        use_fedcm_for_prompt: true,
        context: "signin",
      });
      ready = true;
      resolve(window.google);
    };
    if (window.google?.accounts?.id) return done();
    const s = document.createElement("script");
    s.src = "https://accounts.google.com/gsi/client";
    s.async = true; s.defer = true;
    s.onload = done;
    s.onerror = () => { loading = null; reject(new Error("Couldn't load Google sign-in. Check your connection.")); };
    document.head.appendChild(s);
  });
  return loading;
}
