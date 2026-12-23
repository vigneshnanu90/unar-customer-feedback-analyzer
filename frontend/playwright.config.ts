import { defineConfig, devices } from "@playwright/test";
import Module from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

/* Browser E2E for Unar. Specs live in tests/product/e2e (quality task scope).
 * Runs the real FastAPI app (fixture provider, live AI off) on PostgreSQL plus the Vite dev server.
 * Uses the locally installed Microsoft Edge (channel msedge) so no browser download is needed. */
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");
// Specs live outside frontend/, so let them resolve @playwright/test and @axe-core from frontend/node_modules
// (in this process and in the workers, which inherit NODE_PATH).
process.env.NODE_PATH = path.join(here, "node_modules");
(Module as unknown as { _initPaths: () => void })._initPaths();

const API_PORT = 8010;
const WEB_PORT = 5174;
const databaseUrl = process.env.UNAR_E2E_DATABASE_URL ?? "postgresql+psycopg://unar:unar@localhost:55432/unar_e2e";
const python = process.platform === "win32" ? ".venv\\Scripts\\python" : ".venv/bin/python";

export default defineConfig({
  testDir: path.join(root, "tests/product/e2e"),
  outputDir: path.join(root, "reports/quality/test-results"),
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["json", { outputFile: path.join(root, "reports/quality/e2e-results.json") }]],
  use: {
    baseURL: `http://127.0.0.1:${WEB_PORT}`,
    channel: "msedge",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Edge"], channel: "msedge", viewport: { width: 1440, height: 900 } } },
    { name: "mobile", use: { channel: "msedge", viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 } },
  ],
  webServer: [
    {
      command: `${python} -m alembic upgrade head && ${python} -m uvicorn app.main:app --host 127.0.0.1 --port ${API_PORT}`,
      cwd: path.join(root, "backend"),
      url: `http://127.0.0.1:${API_PORT}/health/ready`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        DATABASE_URL: databaseUrl,
        UNAR_INLINE_WORKER: "true",
        UNAR_AI_PROVIDER: "fixture",
        UNAR_LIVE_AI_ENABLED: "false",
        UNAR_FRONTEND_ORIGIN: `http://127.0.0.1:${WEB_PORT}`,
        UNAR_COOKIE_SECURE: "false",
      },
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      cwd: here,
      url: `http://127.0.0.1:${WEB_PORT}`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: { UNAR_API_URL: `http://127.0.0.1:${API_PORT}` },
    },
  ],
});
