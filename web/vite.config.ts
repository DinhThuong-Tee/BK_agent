/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Built into app/web/dist and served by FastAPI (app/web_routes.py) at the site root: every page gets index.html,
// the hashed bundles are under /assets/.

export default defineConfig({
  base: "/",
  plugins: [react()],
  build: { outDir: "../app/web/dist", emptyOutDir: true },
  server: {
    host: "127.0.0.1",
    port: 5173,
    // The API checks the Origin against the request's own host:port, so keep the dev server's Host header.
    proxy: { "/v1": { target: "http://127.0.0.1:8000", changeOrigin: false }, "/health": "http://127.0.0.1:8000" },
  },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test-setup.ts"] },
});
