import type { NextConfig } from "next";

// The browser only ever talks to this origin; Next proxies /api/* to FastAPI.
// No CORS needed, and the backend stays bound to 127.0.0.1.
const API_ORIGIN = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` }];
  },
};

export default config;
