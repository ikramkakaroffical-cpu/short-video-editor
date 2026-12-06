import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV === "development";

const nextConfig: NextConfig = {
  // Build plain HTML/CSS/JS into out/, which the FastAPI backend serves.
  output: "export",
  // Not supported with static export (see Next.js static-exports guide).
  cacheComponents: false,
  partialPrefetching: false,
  // Only for `npm run dev`: send /api calls to the backend on port 8000.
  ...(isDev && {
    async rewrites() {
      return [{ source: "/api/:path*", destination: "http://localhost:8000/api/:path*" }];
    },
  }),
};

export default nextConfig;
