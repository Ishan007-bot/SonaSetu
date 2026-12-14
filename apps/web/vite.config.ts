import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { VitePWA } from "vite-plugin-pwa";

const API = process.env.VITE_API_PROXY ?? "http://localhost:8000";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      // our own service worker (src/sw.ts): precache + offline outbox sync (build.md section 8)
      strategies: "injectManifest",
      srcDir: "src",
      filename: "sw.ts",
      registerType: "autoUpdate",
      injectRegister: false,
      injectManifest: {
        globPatterns: ["**/*.{js,css,html,woff2,svg,png,webmanifest}"],
        maximumFileSizeToCacheInBytes: 3 * 1024 * 1024,
      },
      devOptions: { enabled: false, type: "module" },
      manifest: {
        name: "SonaSetu",
        short_name: "SonaSetu",
        description: "Every gram of gold in job-work, accounted for.",
        lang: "en",
        start_url: "/",
        scope: "/",
        display: "standalone",
        orientation: "portrait",
        background_color: "#FAF6EE",
        theme_color: "#1C1812",
        icons: [
          { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
    }),
  ],
  server: { port: 5173, proxy: { "/api": API, "/.well-known": API } },
  preview: { port: 4173, proxy: { "/api": API, "/.well-known": API } },
  build: {
    target: "es2022",
    rollupOptions: {
      output: {
        // the 3D background is a separate chunk, loaded only on showcase screens (build.md 8.1)
        manualChunks: (id) => (/node_modules\/(three|vanta)\//.test(id) ? "vanta" : undefined),
      },
    },
  },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
