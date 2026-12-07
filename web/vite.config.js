import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import scanApi from "./scan-api.js";

export default defineConfig({
  plugins: [react(), scanApi()],
  server: { port: 5173, open: false },
});
