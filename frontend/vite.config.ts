import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv, type Plugin } from "vite";

/**
 * Content-Security-Policy for the production build (a <meta> tag, so it works on any static host).
 * Only our own scripts and styles run; the API is same-origin (/api is proxied or rewritten to Django).
 * Images may come from any HTTPS host because map tiles and uploaded photos live on other domains.
 * Not applied in `npm run dev`, where Vite's hot reload needs inline scripts.
 */
const CSP = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self'",
  "img-src 'self' data: blob: https:",
  "font-src 'self'",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

function contentSecurityPolicy(): Plugin {
  return {
    name: "content-security-policy",
    apply: "build",
    transformIndexHtml: () => [
      { tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: CSP }, injectTo: "head-prepend" },
    ],
  };
}

// In development the API is proxied, so the browser sees one origin
// (no CORS, and the httpOnly refresh cookie just works).
export default defineConfig(({ mode }) => {
  const api = loadEnv(mode, ".", "VITE_").VITE_API_PROXY || "http://127.0.0.1:8000";
  // changeOrigin stays false: Django then sees the browser's Host (e.g. localhost:5173) and builds
  // photo URLs on that same origin, which the Content-Security-Policy allows.
  const proxy = {
    "/api": { target: api, changeOrigin: false },
    "/media": { target: api, changeOrigin: false },
  };
  return {
    plugins: [react(), tailwindcss(), contentSecurityPolicy()],
    server: { port: 5173, proxy },
    preview: { port: 4173, proxy },
  };
});
