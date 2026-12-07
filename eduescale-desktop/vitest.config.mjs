import { defineConfig } from "vitest/config";

export default defineConfig({
    test: {
        include: ["tests/{unit,integration}/js/**/*.test.mjs"],
        coverage: {
            provider: "v8",
            include: [".map-build/generated/map*.js"],
            reporter: ["text"],
        },
    },
});
