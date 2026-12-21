import { defineConfig } from "@playwright/test";

if (!process.env.HIYORI_BUDGET) {
  throw new Error("請透過 npm scripts 啟動資源監控");
}

export default defineConfig({
  workers: 1,
  use: {
    launchOptions: { args: ["--disable-gpu", "--renderer-process-limit=2", "--disable-audio-output"] },
    baseURL: "http://127.0.0.1:5175",
    channel: "chrome",
    viewport: { width: 1280, height: 850 },
  },
  webServer: [
    {
      command: "cd .. && make api",
      url: "http://127.0.0.1:8777/api/voice",
      reuseExistingServer: true,
    },
    {
      command: "npm run dev",
      url: "http://127.0.0.1:5175",
      reuseExistingServer: true,
    },
  ],
});
