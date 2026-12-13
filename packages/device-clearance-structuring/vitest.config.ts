import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    name: "device-clearance-structuring",
    environment: "node",
    include: ["test/**/*.test.ts"],
  },
});
