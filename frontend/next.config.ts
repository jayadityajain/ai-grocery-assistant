import type { NextConfig } from "next";

// Where the FastAPI backend runs. The browser only ever talks to the Next.js origin
// (http://localhost:3000); Next forwards every /api/... request to the backend.
// One origin: no CORS, and no other website can call the backend from your browser.
// 127.0.0.1 (not "localhost") avoids an IPv6 lookup problem on Windows.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  experimental: {
    // The forwarder below gives up after 30 s by default. A chat answer can wait longer than that when the AI
    // proxy's limit (10 requests/min) is reached: the backend then waits for a free slot instead of failing.
    proxyTimeout: 180_000,
  },
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/api/:path*` }];
  },
};

export default nextConfig;
