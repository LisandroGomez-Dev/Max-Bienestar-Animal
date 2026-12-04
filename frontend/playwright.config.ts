import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:3002",
    channel: "msedge",
    headless: true,
    viewport: { width: 1366, height: 820 },
  },
});
