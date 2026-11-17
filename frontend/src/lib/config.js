const raw = (import.meta.env.VITE_API_BASE_URL || "").trim();
export const API_BASE = raw ? (raw.endsWith("/") ? raw : raw + "/") : "";
export const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "";
export const ROUTER = import.meta.env.VITE_ROUTER || "browser";
