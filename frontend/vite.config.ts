import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// `npm run build` writes the app into ../desktop/frontend/dist, which the Go app embeds.
// `npm run dev` runs a hot-reloading UI and forwards /api to the Go app (FOREAI_HTTP=127.0.0.1:8765).
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../desktop/frontend/dist",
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
