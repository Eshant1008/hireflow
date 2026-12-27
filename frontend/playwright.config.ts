import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  outputDir: process.env.PW_OUTPUT_DIR || "../.tmp-playwright-results",
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:13100",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    headless: true,
  },
});
