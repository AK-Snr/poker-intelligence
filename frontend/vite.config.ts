import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    proxy: {
      "/api":
        loadEnv(mode, process.cwd(), "").POKER_API_URL ||
        "http://127.0.0.1:8000",
    },
  },
  preview: { host: "127.0.0.1" },
}));
