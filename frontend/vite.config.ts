import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// `npm run build` writes the app into ../static, which app.py serves.
// `npm run dev` runs a hot-reloading UI and forwards /api to the Python app.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../static",
    emptyOutDir: true,
  },
  server: {
    proxy: { "/api": "http://127.0.0.1:8765" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
  },
});
