import type { NextConfig } from "next";

import { BACKEND_PAGES, DEMO } from "./src/lib/demo";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // The online demo has no backend: its pages lead to the start page
  async redirects() {
    if (!DEMO) return [];
    return BACKEND_PAGES.map((source) => ({ source, destination: "/", permanent: false }));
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
