import { defineConfig, devices } from "@playwright/test";

// Runs against a full stack started by `just test-e2e` (Caddy with `tls internal`).

// The ADR 0004 gate holds in Firefox too: the editing tests also run there when E2E_FIREFOX is
// set (CI does; on Linux under xvfb-run, as headless Firefox has no WebGL2 without a display).
const firefox = {
  name: "firefox",
  testMatch: /editing\.spec\.ts/,
  use: {
    ...devices["Desktop Firefox"],
    viewport: { width: 1366, height: 768 },
    // Headless Firefox blocks WebGL on software rendering; MapLibre needs WebGL2.
    launchOptions: { firefoxUserPrefs: { "webgl.force-enabled": true } },
  },
};

const chrome = { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 768 } };
const CUSTOMER_WRITES = /customers\.spec\.ts/;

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
      testIgnore: CUSTOMER_WRITES,
      use: chrome,
    },
    // Adding and moving Customers changes the counts other tests read (reports, filters), so
    // these run once the rest is done.
    {
      name: "chromium-customers",
      testMatch: CUSTOMER_WRITES,
      dependencies: ["chromium"],
      use: chrome,
    },
    ...(process.env.E2E_FIREFOX ? [firefox] : []),
  ],
});
