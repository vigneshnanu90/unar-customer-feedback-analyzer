/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";

const api = process.env.UNAR_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": api, "/health": api, "/docs": api, "/openapi.json": api },
  },
  preview: { port: 4173, proxy: { "/api": api, "/health": api } },
  build: {
    chunkSizeWarningLimit: 700,
    rollupOptions: {
      output: {
        // Core libraries every page needs go in one cached vendor chunk; everything else (Recharts and its
        // dependencies, TanStack Table) is split automatically and loads with the lazy route that uses it.
        manualChunks(id: string) {
          if (/node_modules[\\/](react|react-dom|scheduler|react-router|react-router-dom|@tanstack[\\/]react-query|@tanstack[\\/]query-core|@radix-ui|motion|motion-dom|motion-utils|framer-motion|openapi-fetch|lucide-react|clsx|tailwind-merge|class-variance-authority)[\\/]/.test(id)) return "vendor";
          return undefined;
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    css: false,
  },
});
