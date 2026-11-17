import { useAuth } from "../state/auth";

export const PageSkeleton = () => <div className="wrap page"><div className="skeleton" style={{ height: 320 }} /></div>;

// The session may still be fine: we just couldn't ask the server, so don't send people to sign in.
export function AuthUnavailable() {
  const { authError, retryAuth } = useAuth();
  return (
    <div className="wrap center">
      <h1 className="display">We can't load your account</h1>
      <p className="muted" role="alert">{authError}</p>
      <button className="btn" onClick={retryAuth}>Try again</button>
    </div>
  );
}
