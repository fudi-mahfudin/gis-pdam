import { defineConfig, devices } from "@playwright/test";

// Runs against a full stack started by `just test-e2e` (Caddy with `tls internal`).
export default defineConfig({
  testDir: "e2e",
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "https://localhost:18443",
    ignoreHTTPSErrors: true,
    viewport: { width: 1366, height: 768 },
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 768 } },
    },
    // The ADR 0004 gate holds in Firefox too: the editing tests run there as well.
    {
      name: "firefox",
      testMatch: /editing\.spec\.ts/,
      use: {
        ...devices["Desktop Firefox"],
        viewport: { width: 1366, height: 768 },
        // Headless Firefox blocks WebGL on software rendering; MapLibre needs WebGL2.
        launchOptions: { firefoxUserPrefs: { "webgl.force-enabled": true } },
      },
    },
  ],
});
