import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // The map style lives in ../styles (shared with Maputnik), outside the web root.
  server: { fs: { allow: [".", "../styles"] } },
  test: { include: ["src/**/*.test.ts"], environment: "node" },
});
