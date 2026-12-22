import type { NextConfig } from "next";

// STATIC_EXPORT=1 builds a self-contained site that replays the cached runs without an API.
const config: NextConfig = {
  output: process.env.STATIC_EXPORT ? "export" : process.env.VERCEL ? undefined : "standalone",
  devIndicators: false,
};
export default config;
