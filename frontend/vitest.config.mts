import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./", import.meta.url)) },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./tests/setup.ts"],
    include: ["tests/**/*.test.{ts,tsx}"],
    // Generous limits: jsdom start-up alone can take many seconds on a busy machine.
    testTimeout: 20_000,
    hookTimeout: 20_000,
    // One jsdom per worker instead of per file (per-file isolation is kept).
    pool: "vmThreads",
  },
});
