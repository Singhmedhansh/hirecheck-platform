import { defineConfig, devices } from "@playwright/test";
import path from "node:path";

const API_PORT = 8100;
const WEB_PORT = 3100;
const backend = path.resolve(__dirname, "..", "backend");
const venvPython = process.platform === "win32" ? path.join(backend, ".venv", "Scripts", "python.exe") : path.join(backend, ".venv", "bin", "python");

// These tests drive HireCheck's OWN UI only. Backend dependencies (job boards, websites, DNS, mail) are fixtures
// served by backend/tests/e2e_server.py. No third-party site is ever automated.
export default defineConfig({
  testDir: "./e2e",
  timeout: 240_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${WEB_PORT}`, trace: "retain-on-failure", screenshot: "only-on-failure", ...devices["Desktop Chrome"] },
  webServer: [
    {
      command: `"${venvPython}" -m tests.e2e_server --port ${API_PORT} --frontend-origin http://127.0.0.1:${WEB_PORT}`,
      cwd: backend,
      url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 90_000,
    },
    {
      command: `npx next dev --hostname 127.0.0.1 --port ${WEB_PORT}`,
      cwd: __dirname,
      env: { API_URL: `http://127.0.0.1:${API_PORT}` },
      url: `http://127.0.0.1:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
