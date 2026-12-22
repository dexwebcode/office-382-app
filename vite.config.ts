import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "./",
  build: { target: "es2021", chunkSizeWarningLimit: 4000 },
  server: { port: 5173 },
});
