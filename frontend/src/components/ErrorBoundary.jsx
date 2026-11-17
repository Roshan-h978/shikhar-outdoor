import { Component } from "react";
import { Link, useLocation } from "react-router-dom";
import { PageSkeleton } from "./PageState";

const RELOAD_KEY = "so_chunk_reload";
const RELOAD_WINDOW = 60000;
const CHUNK_ERROR = /dynamically imported module|Importing a module script failed|Unable to preload CSS|Loading (CSS )?chunk|ChunkLoadError/i;

// A new deploy removes the old hashed chunks, so a tab left open can ask for a file
// that is gone. One reload picks up the new build; the guard stops a reload loop.
function mayReload() {
  try { return Date.now() - Number(sessionStorage.getItem(RELOAD_KEY) || 0) > RELOAD_WINDOW; } catch { return false; }
}

class Boundary extends Component {
  state = { error: null, reloading: false };

  static getDerivedStateFromError(error) {
    return { error, reloading: CHUNK_ERROR.test(`${error?.name} ${error?.message}`) && mayReload() };
  }

  componentDidCatch(error) {
    if (!this.state.reloading) { console.error(error); return; }
    try { sessionStorage.setItem(RELOAD_KEY, String(Date.now())); } catch { /* mayReload already said no */ }
    window.location.reload();
  }

  componentDidUpdate(prev) {
    if (this.state.error && prev.resetKey !== this.props.resetKey) this.setState({ error: null, reloading: false });
  }

  render() {
    if (!this.state.error) return this.props.children;
    if (this.state.reloading) return <PageSkeleton />;
    return (
      <div className="wrap center" role="alert">
        <h1 className="display">Something went wrong</h1>
        <p className="muted">This page couldn't load. Your pack is safe. Reload to try again.</p>
        <button className="btn" onClick={() => window.location.reload()}>Reload the page</button>
        <Link to="/" className="link">Go to the home page</Link>
      </div>
    );
  }
}

// Moving to another route clears the error, so the header and footer stay usable.
export default function ErrorBoundary({ children }) {
  const { pathname } = useLocation();
  return <Boundary resetKey={pathname}>{children}</Boundary>;
}
