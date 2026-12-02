/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The API serves its routes at the root; the web app calls them under /api (keeps SPA paths such as
// /sites free) and the proxy strips the prefix. Production reverse proxy does the same (D-041).
const API = process.env.SUNOWL_API ?? "http://127.0.0.1:8000";
const strip = (path: string) => path.replace(/^\/api/, "");
const proxy = {
  "/api/ws": { target: API.replace(/^http/, "ws"), ws: true, rewrite: strip },
  "/api": { target: API, rewrite: strip },
};

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy,
  },
  preview: {
    proxy,
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
