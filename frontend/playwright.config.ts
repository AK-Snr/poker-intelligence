import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  workers: 1,
  use: { baseURL: "http://127.0.0.1:5174", headless: true },
  webServer: [
    {
      command:
        "cd .. && POKER_DB=frontend/test-results/e2e.db uv run --frozen uvicorn backend.api.main:app --host 127.0.0.1 --port 8001",
      url: "http://127.0.0.1:8001/api/health",
      reuseExistingServer: false,
      timeout: 30000,
    },
    {
      command:
        "POKER_API_URL=http://127.0.0.1:8001 npm run dev -- --port 5174 --strictPort",
      url: "http://127.0.0.1:5174",
      reuseExistingServer: false,
      timeout: 30000,
    },
  ],
  reporter: "list",
});
