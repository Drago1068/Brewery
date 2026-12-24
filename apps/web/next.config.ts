import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  experimental: {
    // BeerSmith backups are uploaded through the /api proxy (base64, files up to 25 MB).
    proxyClientMaxBodySize: "40mb",
    // AI answers take a minute or more; the proxy gives up after 30 seconds by default.
    proxyTimeout: 300_000,
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.API_INTERNAL_URL ?? "http://localhost:8000"}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;

