import { defineConfig } from "@playwright/test";

// End-to-end tests run against an ALREADY RUNNING site (dev server + API):
//   E2E_BASE_URL=http://localhost:3000 npm run e2e
// No web server is started from here, and no browser is downloaded: the
// installed Google Chrome is used (channel "chrome").
export default defineConfig({
  testDir: "./e2e",
  // the build endpoints are rate-limited (40/min per IP): one worker, no retries storm
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    channel: "chrome",
    locale: "fa-IR",
    trace: "retain-on-failure",
  },
});
