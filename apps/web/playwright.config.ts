// End-to-end tests (build.md section 13). Needs the API running: `docker compose up -d db api`
// and the demo seed. The production build is served by `vite preview` (service worker included).
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  timeout: 120_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    ...devices["Pixel 7"],
    // E2E_BASE_URL points the tests at a deployed stack (Caddy, e.g. http://localhost:8088); otherwise vite preview
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:4173",
    serviceWorkers: "allow",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: process.env.E2E_BASE_URL ? undefined : {
    command: "npx vite build && npx vite preview --port 4173 --strictPort",
    url: "http://localhost:4173",
    timeout: 180_000,
    reuseExistingServer: true,
  },
});
