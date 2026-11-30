import type { NextConfig } from "next";

// The browser only ever talks to this origin; Next proxies /api/* to FastAPI.
// No CORS needed, and the backend stays bound to 127.0.0.1.
const API_ORIGIN = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  // The browser tests build into their own folder so they never overwrite the app's `.next`.
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  // Model calls (CV reading, document generation) can take minutes; the proxy's default timeout
  // would drop the connection with "socket hang up" while the API is still working.
  experimental: { proxyTimeout: 15 * 60 * 1000 },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` }];
  },
};

export default config;
