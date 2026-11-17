import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// base can be overridden for sub-path hosting (e.g. previews): VITE_BASE=./
export default defineConfig(({ command, mode }) => {
  // The "" prefix returns every variable from the .env files and process.env.
  const env = loadEnv(mode, process.cwd(), "");
  if (command === "build" && !env.VITE_API_BASE_URL?.trim()) {
    throw new Error("VITE_API_BASE_URL is missing. Set it to your API URL, for example https://<your-api>.onrender.com/api/");
  }

  return {
    plugins: [react()],
    base: process.env.VITE_BASE || "/",
    build: { sourcemap: false, chunkSizeWarningLimit: 700 },
  };
});
