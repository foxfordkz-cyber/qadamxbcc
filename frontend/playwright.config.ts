import { defineConfig, devices } from "@playwright/test";

// Browser tests for the jury-facing demo. They start `next dev` in demo mode (no backend):
//   npx playwright test
// Set PLAYWRIGHT_BASE_URL to test an already running preview instead, and
// PLAYWRIGHT_CHROMIUM_EXECUTABLE to use a system Chromium.
const port = Number(process.env.PLAYWRIGHT_PORT ?? 3107);
const external = process.env.PLAYWRIGHT_BASE_URL;
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE;

export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  outputDir: "../.local-checks/playwright-results",
  use: {
    baseURL: external ?? `http://127.0.0.1:${port}`,
    ...devices["Pixel 7"],
    launchOptions: executablePath ? { executablePath } : undefined,
  },
  webServer: external ? undefined : {
    command: `npx next dev --webpack -H 127.0.0.1 -p ${port}`,
    url: `http://127.0.0.1:${port}/mobile`,
    timeout: 180_000,
    // A fresh server: the demo keeps transfers (and active holds) in memory.
    reuseExistingServer: false,
    env: { BCC_API_MODE: "demo", BCC_DEMO_ACTIONS_ENABLED: "true", NEXT_TELEMETRY_DISABLED: "1" },
  },
});
