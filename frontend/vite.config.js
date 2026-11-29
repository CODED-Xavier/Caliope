import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the browser talks to Vite (port 5173) and Vite forwards /api to the backend.
export default defineConfig({
  plugins: [react()],
  build: { chunkSizeWarningLimit: 900 },  // served from this PC: one file is fine
  server: {
    port: 5173,
    proxy: { "/api": { target: "http://127.0.0.1:8000", changeOrigin: true } },
  },
});
