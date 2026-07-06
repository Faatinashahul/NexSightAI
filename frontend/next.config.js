/** @type {import('next').NextConfig} */
const BACKEND = process.env.DIOS_API_URL || "http://localhost:8000";
const nextConfig = {
  // Proxy API calls to the FastAPI backend so the browser stays same-origin
  // (no CORS) and the API base is just "/api".
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND}/:path*` }];
  },
};
module.exports = nextConfig;
