import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

// Browser tests run against their own copy of the app: ports 3100 (UI) and 8100 (API), a throwaway
// data folder (APP_DATA_DIR) seeded by e2e/support/seed.py, and a separate Next build folder.
// Your real app on 3000/8000 and your real data/ are never touched. No Ollama is needed:
// the tests seed jobs directly and exercise everything that does not call the model.
const UI = process.env.BASE_URL ?? "http://127.0.0.1:3100";
const API = process.env.API_URL ?? "http://127.0.0.1:8100";
const root = path.resolve(process.cwd(), "..");
const DATA_DIR = process.env.E2E_DATA_DIR ?? path.join(root, ".e2e-data");

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false, // one shared database
  workers: 1,
  retries: 0, // the mutating specs (applications) are not retry-safe: a retry would find the job already changed
  reporter: [["list"], ["html", { outputFolder: "playwright-report", open: "never" }], ["junit", { outputFile: "test-results/junit.xml" }]],
  use: {
    baseURL: UI,
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    trace: "retain-on-failure-and-retries",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
    channel: "chrome", // your installed Chrome: no browser download
  },
  projects: [
    // Everything except the digest import, which adds jobs and so runs afterwards in its own project.
    { name: "chrome", testIgnore: /digest-import\.spec\.ts/, use: { ...devices["Desktop Chrome"], channel: "chrome" } },
    { name: "imports", testMatch: /digest-import\.spec\.ts/, dependencies: ["chrome"], use: { ...devices["Desktop Chrome"], channel: "chrome" } },
  ],
  webServer: [
    {
      command: "uv run python frontend/e2e/support/seed.py && uv run uvicorn --factory api.app:create_app --host 127.0.0.1 --port 8100",
      cwd: root,
      url: `${API}/api/health`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: { APP_DATA_DIR: DATA_DIR },
    },
    {
      command: "npm run build && npx next start -H 127.0.0.1 -p 3100",
      url: UI,
      reuseExistingServer: false,
      timeout: 240_000,
      env: { API_ORIGIN: API, NEXT_DIST_DIR: ".next-e2e" },
    },
  ],
});
