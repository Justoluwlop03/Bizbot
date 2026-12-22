import type { NextConfig } from "next";

// Note: rewrites are resolved at build time, so set BACKEND_URL before `next build`.
const BACKEND = (process.env.BACKEND_URL || "http://localhost:8000").trim().replace(/\/+$/, "");
if (process.env.VERCEL && !process.env.BACKEND_URL) {
  // Without it every /api call would go to localhost and the dashboard would just spin.
  throw new Error("Set BACKEND_URL (your Render backend address, e.g. https://bizbot-xyz.onrender.com) in Vercel → Settings → Environment Variables, then redeploy.");
}
if (process.env.VERCEL && !/^https:\/\//.test(BACKEND)) {
  throw new Error(`BACKEND_URL must start with https:// (got "${BACKEND}")`);
}

const nextConfig: NextConfig = {
  // The admin is a fully authenticated, client-rendered dashboard: every page
  // reads live data through the FastAPI backend. Requests are proxied so the
  // session cookie stays first-party (same origin) and CSRF protection works.
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${BACKEND}/api/:path*` },
      { source: "/media/:path*", destination: `${BACKEND}/media/:path*` },
      // Lets one HTTPS domain serve both the dashboard and Telegram's webhook.
      { source: "/telegram/:path*", destination: `${BACKEND}/telegram/:path*` },
    ];
  },
  // Docker builds set NEXT_OUTPUT=standalone for a small self-contained server;
  // locally `npm run build && npm start` keeps working as usual.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  poweredByHeader: false,
  experimental: {
    // AI replies can take a while (several tool rounds, or slower free models): don't cut the
    // proxied request to the backend at Next's 30s default.
    proxyTimeout: 180_000,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
