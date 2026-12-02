import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

// Browser tests run against their own copy of the app: ports 3100 (UI) and 8100 (API), a throwaway
// data folder (APP_DATA_DIR) seeded by e2e/support/seed.py, and a separate Next build folder.
// Your real app on 3000/8000 and your real data/ are never touched. No Ollama is needed:
// the tests seed jobs directly and exercise everything that does not call the model.
const UI = process.env.BASE_URL ?? "http://127.0.0.1:3100";
const API = process.env.API_URL ?? "http://127.0.0.1:8100";
const root = path.resolve(process.cwd(), "..");
const MODEL = process.env.FAKE_OLLAMA_URL ?? "http://127.0.0.1:11500";
const DATA_DIR = process.env.E2E_DATA_DIR ?? path.join(root, ".e2e-data");

const ADDS_DATA = /(digest-import|generate-documents|delete-job|sponsorship-warning)\.spec\.ts/;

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
    // Everything except the specs that add data (a digest import adds jobs; generate-documents uploads a CV, which
    // the Profile specs assert is absent; delete-job and sponsorship-warning create and remove jobs). Those run afterwards in their own project.
    { name: "chrome", testIgnore: ADDS_DATA, use: { ...devices["Desktop Chrome"], channel: "chrome" } },
    { name: "imports", testMatch: ADDS_DATA, dependencies: ["chrome"], use: { ...devices["Desktop Chrome"], channel: "chrome" } },
  ],
  webServer: [
    {
      // A stand-in for Ollama (see e2e/support/fake-ollama.mjs): the API reads the CV and writes documents through it.
      command: "node e2e/support/fake-ollama.mjs",
      url: `${MODEL}/api/tags`,
      reuseExistingServer: false,
      timeout: 20_000,
      env: { FAKE_OLLAMA_PORT: new URL(MODEL).port },
    },
    {
      command: "uv run python frontend/e2e/support/seed.py && uv run uvicorn --factory api.app:create_app --host 127.0.0.1 --port 8100",
      cwd: root,
      url: `${API}/api/health`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: { APP_DATA_DIR: DATA_DIR, OLLAMA_HOST: MODEL },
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
