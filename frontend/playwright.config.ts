import { defineConfig } from "@playwright/test";

const restart = process.env.EVOLUTIONX_E2E_RESTART === "1";
const frontendPort = process.env.EVOLUTIONX_FRONTEND_PORT ?? (restart ? "3091" : "3000");
const backendPort = process.env.EVOLUTIONX_BACKEND_PORT ?? "8091";

export default defineConfig({
  testDir: "./tests",
  ...(restart && { testMatch: "**/persistence.spec.ts" }),
  workers: 1,
  timeout: 60_000,
  expect: { timeout: restart ? 18_000 : 5_000 },
  use: {
    baseURL: "http://127.0.0.1:" + frontendPort,
    channel: process.env.EVOLUTIONX_TEST_CHANNEL || "msedge",
    viewport: { width: 1440, height: 900 },
    launchOptions: { args: process.env.EVOLUTIONX_RENDER_DRIVER === "default" ? [] :
      ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] },
  },
  ...(restart && { webServer: {
    command: `node node_modules/next/dist/bin/next dev --hostname 127.0.0.1 --port ${frontendPort}`,
    url: `http://127.0.0.1:${frontendPort}`,
    env: { NEXT_PUBLIC_EVOLUTIONX_API: `http://127.0.0.1:${backendPort}`, EVOLUTIONX_NEXT_DIST: `.next/restart-${frontendPort}` },
    timeout: 60_000,
  } }),
});
