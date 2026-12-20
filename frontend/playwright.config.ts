import path from "node:path";
import { fileURLToPath } from "node:url";

import { defineConfig, devices } from "@playwright/test";

const here = path.dirname(fileURLToPath(import.meta.url));
const backendDir = path.resolve(here, "..", "backend");
const python =
  process.env.GUIDAI_PYTHON ?? (process.platform === "win32" ? path.join(backendDir, ".venv", "Scripts", "python.exe") : path.join(backendDir, ".venv", "bin", "python"));
const backendPort = process.env.GUIDAI_E2E_BACKEND_PORT ?? "8100";
const frontendPort = process.env.GUIDAI_E2E_FRONTEND_PORT ?? "5174";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: `http://127.0.0.1:${frontendPort}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    acceptDownloads: true,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1360, height: 900 } } }],
  webServer: [
    {
      command: `"${python}" "${path.join(backendDir, "scripts", "e2e_server.py")}"`,
      url: `http://127.0.0.1:${backendPort}/api/health/`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { GUIDAI_E2E_BACKEND_PORT: backendPort },
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${frontendPort} --strictPort`,
      url: `http://127.0.0.1:${frontendPort}`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { GUIDAI_BACKEND_URL: `http://127.0.0.1:${backendPort}`, GUIDAI_FRONTEND_PORT: frontendPort },
    },
  ],
});
