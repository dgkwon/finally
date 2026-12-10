import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

// Production builds are a static export served by FastAPI (PLAN.md Section 11).
// In development only, /api/* is proxied to the local backend so the code can
// keep using relative same-origin paths.
export default function config(phase: string): NextConfig {
  const base: NextConfig = {
    turbopack: {
      rules: {
        "*.css": {
          loaders: ["@tailwindcss/turbopack"],
          as: "*.css",
        },
      },
    },
  };
  if (phase === PHASE_DEVELOPMENT_SERVER) {
    return {
      ...base,
      // gzip would buffer the proxied SSE stream (/api/stream/prices) indefinitely.
      compress: false,
      async rewrites() {
        return [{ source: "/api/:path*", destination: "http://localhost:8000/api/:path*" }];
      },
    };
  }
  return { ...base, output: "export", images: { unoptimized: true } };
}
