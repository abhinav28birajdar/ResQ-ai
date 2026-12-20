import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 65000,
  expect: { timeout: 12000 },
  reporter: "list",
  use: {
    baseURL: process.env.RESQ_TEST_WEB || "http://127.0.0.1:3436",
    channel: process.env.RESQ_BROWSER || "chrome",
    headless: true,
    viewport: { width: 1440, height: 960 },
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
});
