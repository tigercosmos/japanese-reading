import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

if (!process.env.HIYORI_BUDGET) {
  throw new Error("請透過 npm scripts 啟動資源監控");
}

export default defineConfig({
  plugins: [react(), {
    name: "hiyori-offline",
    apply: "build",
    generateBundle(_, bundle) {
      const assets = ["logo.svg", "maneki.png", "satoyama.png", "manifest.webmanifest",
        "icon-180.png", "icon-192.png", "icon-512.png"];
      const worker = readFileSync("sw.js", "utf8");
      const hash = createHash("sha256").update(worker).update(readFileSync("index.html"));
      for (const name of assets) hash.update(readFileSync("public/" + name));
      const paths = ["/", ...assets.map(name => "/" + name),
        ...Object.keys(bundle).filter(name => name.startsWith("assets/")).map(name => "/" + name)];
      const version = hash.update(JSON.stringify(paths)).digest("hex").slice(0, 16);
      this.emitFile({ type: "asset", fileName: "sw.js", source:
        `const VERSION = "${version}";\nconst SHELL = ${JSON.stringify(paths)};\n` + worker });
    },
  }],
  server: {
    host: "0.0.0.0",
    allowedHosts: ["acliu-main-pc"],
    port: 5175,
    strictPort: true,
    proxy: {
      "/api": { target: "http://127.0.0.1:8777", changeOrigin: false },
    },
  },
});
