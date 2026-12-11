import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

const BACKEND = "http://localhost:8000";

const base: NextConfig = {
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
};

// Production: a static export served by FastAPI (same origin).
// Development (`npm run dev` on :3000): proxy /api to the backend so the code keeps
// using relative /api paths and no CORS is needed. Compression is off so SSE isn't buffered.
export default function config(phase: string): NextConfig {
  if (phase === PHASE_DEVELOPMENT_SERVER) {
    return {
      ...base,
      compress: false,
      async rewrites() {
        return [{ source: "/api/:path*", destination: `${BACKEND}/api/:path*` }];
      },
    };
  }
  return { ...base, output: "export", images: { unoptimized: true } };
}
