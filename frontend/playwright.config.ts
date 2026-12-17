import { defineConfig } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

// The demo password is read from the project .env so it never appears in test code.
function demoPassword(): string {
  if (process.env.DEMO_USER_PASSWORD) return process.env.DEMO_USER_PASSWORD;
  const env = readFileSync(resolve(__dirname, "../.env"), "utf8");
  const m = env.match(/^DEMO_USER_PASSWORD=(.*)$/m);
  if (!m) throw new Error("DEMO_USER_PASSWORD not found in ../.env");
  return m[1].trim();
}
process.env.DEMO_USER_PASSWORD = demoPassword();

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3010",
    viewport: { width: 1600, height: 1000 },
    screenshot: "only-on-failure",
  },
});
