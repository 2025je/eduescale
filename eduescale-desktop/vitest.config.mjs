import { defineConfig } from "vitest/config";

export default defineConfig({
    test: {
        include: ["tests/{unit,integration}/js/**/*.test.mjs"],
        coverage: {
            provider: "v8",
            include: ["eduescale/gui/assets/maplibre/generated/map*.js"],
            reporter: ["text"],
        },
    },
});
