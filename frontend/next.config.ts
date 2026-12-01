import type { NextConfig } from "next";

const config: NextConfig = {
  agentRules: false,
  devIndicators: false,
  distDir: process.env.EVOLUTIONX_NEXT_DIST ?? ".next",
};

export default config;
