import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api } from "../api";

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);
  const [authError, setAuthError] = useState("");
  const [mfa, setMfa] = useState(null); // { token } while waiting for the authenticator code
  const check = useRef(0); // only the newest session check or sign-in may set the user

  const settle = useCallback((u) => { check.current++; setUser(u); setAuthError(""); setReady(true); return u; }, []);

  const loadUser = useCallback(() => {
    const n = ++check.current;
    api.me()
      .then((u) => { if (n === check.current) settle(u); })
      .catch((e) => { if (n === check.current) { setUser(null); setAuthError(e.message); setReady(true); } });
  }, [settle]);

  useEffect(() => { loadUser(); }, [loadUser]);

  useEffect(() => {
    const expired = () => settle(null);
    window.addEventListener("auth:expired", expired);
    return () => window.removeEventListener("auth:expired", expired);
  }, [settle]);

  const retryAuth = useCallback(() => { setReady(false); loadUser(); }, [loadUser]);
  // Returns the user, or { needsCode } when the authenticator code is needed next.
  const finish = useCallback((r) => {
    if (r?.needsCode) { setMfa({ token: r.mfaToken }); return r; }
    setMfa(null);
    return settle(r);
  }, [settle]);
  const login = useCallback(async (email, password) => finish(await api.login(email, password)), [finish]);
  const verifyMfa = useCallback(async (code) => {
    const { user: u, recoveryCodesLeft } = await api.verifyMfa(mfa.token, code);
    setMfa(null);
    settle(u);
    return { user: u, recoveryCodesLeft };
  }, [mfa, settle]);
  const cancelMfa = useCallback(() => setMfa(null), []);
  const register = useCallback(async (data) => settle(await api.register(data)), [settle]);
  const google = useCallback(async (credential) => finish(await api.googleLogin(credential)), [finish]);
  const setSessionUser = useCallback((u) => settle(u), [settle]);
  const logout = useCallback(() => { api.logout(); setMfa(null); settle(null); }, [settle]);
  const update = useCallback(async (data) => { const u = await api.updateMe(data); setUser((p) => ({ ...p, ...u })); return u; }, []);

  return <Ctx.Provider value={{ user, ready, authError, retryAuth, login, register, google, logout, update, mfa, verifyMfa, cancelMfa, setSessionUser }}>{children}</Ctx.Provider>;
}
