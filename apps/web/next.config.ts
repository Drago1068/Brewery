import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  experimental: {
    // BeerSmith backups are uploaded through the /api proxy (base64, files up to 25 MB).
    proxyClientMaxBodySize: "40mb",
    // AI answers take a minute or more; the proxy gives up after 30 seconds by default.
    proxyTimeout: 300_000,
  },
  async headers() {
    // The app can have a public web address, so keep it out of search engines and other sites' frames.
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Robots-Tag", value: "noindex, nofollow" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "same-origin" },
        ],
      },
    ];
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

