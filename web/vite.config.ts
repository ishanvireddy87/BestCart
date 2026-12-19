import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const api = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    // Same-origin in development: the page calls the API through the dev server.
    proxy: { "/platforms": api, "/compare": api, "/history": api, "/health": api },
  },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
