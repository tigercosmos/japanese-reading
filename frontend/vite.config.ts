import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

if (!process.env.HIYORI_BUDGET) {
  throw new Error("請透過 npm scripts 啟動資源監控");
}

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5175,
    strictPort: true,
    proxy: {
      "/api": { target: "http://127.0.0.1:8777", changeOrigin: false },
    },
  },
});
