import type { NextConfig } from "next";

// ClipForge Studio is a local, client-rendered app talking to the local API on
// 127.0.0.1:8000. No telemetry, no remote images, no external requests.
const nextConfig: NextConfig = {
  output: process.env.CLIPSCOUT_PACK ? "standalone" : undefined,
  reactCompiler: true,
  poweredByHeader: false,
  devIndicators: false,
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
