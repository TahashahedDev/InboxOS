import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Proxy /api/* to the FastAPI backend during development.
  // In production, configure your reverse proxy (nginx/caddy) to handle this.
  async rewrites() {
    const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
    return [
      { source: "/api/:path*", destination: `${backend}/api/:path*` },
      { source: "/health", destination: `${backend}/health` },
      { source: "/ready", destination: `${backend}/ready` },
    ];
  },
  webpack(config, { dev }) {
    if (dev) {
      // Batch file-change events to reduce HMR thrashing and stale chunk 404s
      config.watchOptions = {
        aggregateTimeout: 200,
        poll: false,
      };
    }
    return config;
  },
};

export default nextConfig;
