import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// Open the connection to the API (and Google sign-in) while the page is still loading,
// so the first product request doesn't also pay for DNS, TCP and TLS.
function preconnect(apiBase) {
  let origin = "";
  try { origin = new URL(apiBase).origin; } catch { /* no API URL: nothing to warm up */ }
  return {
    name: "shikhar-preconnect",
    transformIndexHtml() {
      if (!origin) return [];
      return [
        { tag: "link", attrs: { rel: "preconnect", href: origin, crossorigin: "anonymous" }, injectTo: "head-prepend" }, // API calls
        { tag: "link", attrs: { rel: "preconnect", href: origin }, injectTo: "head-prepend" }, // photos
        { tag: "link", attrs: { rel: "dns-prefetch", href: "https://accounts.google.com" }, injectTo: "head" },
      ];
    },
  };
}

// base can be overridden for sub-path hosting (e.g. previews): VITE_BASE=./
export default defineConfig(({ command, mode }) => {
  // The "" prefix returns every variable from the .env files and process.env.
  const env = loadEnv(mode, process.cwd(), "");
  if (command === "build" && !env.VITE_API_BASE_URL?.trim()) {
    throw new Error("VITE_API_BASE_URL is missing. Set it to your API URL, for example https://<your-api>.onrender.com/api/");
  }

  return {
    plugins: [react(), preconnect(env.VITE_API_BASE_URL?.trim())],
    base: process.env.VITE_BASE || "/",
    build: { sourcemap: false, chunkSizeWarningLimit: 700 },
  };
});
