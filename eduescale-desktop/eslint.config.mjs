import js from "@eslint/js";
import globals from "globals";

const mapGlobals = {
    maplibregl: "readonly",
    pmtiles: "readonly",
    protomapsBasemaps: "readonly",
    EduescaleGeo: "readonly",
    basemaps: "readonly",
    QWebChannel: "readonly",
    qt: "readonly",
};

export default [
    { ignores: ["node_modules/**", ".venv/**", "dist/**", "build/**", "**/vendor/**"] },
    js.configs.recommended,
    {
        files: ["eduescale/gui/assets/maplibre/*.js"],
        languageOptions: {
            sourceType: "script",
            globals: { ...globals.browser, ...mapGlobals },
        },
    },
    {
        // Los scripts del mapa comparten funciones y variables globales entre sí.
        files: ["eduescale/gui/assets/maplibre/map-layers.js", "eduescale/gui/assets/maplibre/map-styles.js"],
        rules: { "no-unused-vars": ["error", { vars: "local" }] },
    },
    {
        files: ["eduescale/gui/assets/maplibre/map.js"],
        languageOptions: {
            globals: {
                MAP_STYLES: "readonly",
                addBoundaryLayers: "readonly",
                mapStyleDefinition: "readonly",
                setOfflineMapBaseUrl: "readonly",
                offlineMapBase: "readonly",
            },
        },
    },
    {
        files: ["scripts/**/*.mjs"],
        languageOptions: { sourceType: "module", globals: globals.node },
    },
    {
        files: ["tests/js/**/*.cjs"],
        languageOptions: { sourceType: "commonjs", globals: globals.node },
    },
];

