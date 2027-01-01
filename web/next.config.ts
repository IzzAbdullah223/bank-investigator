import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone", // a small build with only the needed files, for Docker
  cacheComponents: true,
  partialPrefetching: true,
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
