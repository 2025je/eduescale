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
        files: [".map-build/generated/*.js"],
        languageOptions: {
            sourceType: "script",
            globals: { ...globals.browser, ...mapGlobals },
        },
    },
    {
        // Los scripts del mapa comparten funciones y variables globales entre sí.
        files: [
            ".map-build/generated/map-layers.js",
            ".map-build/generated/map-styles.js",
        ],
        rules: { "no-unused-vars": ["error", { vars: "local" }] },
    },
    {
        files: [".map-build/generated/map.js"],
        languageOptions: {
            globals: {
                MAP_STYLES: "readonly",
                addBoundaryLayers: "readonly",
                storeLayerStyles: "readonly",
                runLayerOps: "readonly",
                mapStyleDefinition: "readonly",
                setOfflineMapBaseUrl: "readonly",
                offlineMapBase: "readonly",
            },
        },
    },
    {
        files: ["tests/integration/gui/qml/js/*.js"],
        languageOptions: {
            sourceType: "script",
            globals: {
                ...globals.browser,
                map: "readonly",
                maplibregl: "readonly",
                bridge: "readonly",
                schoolLayer: "readonly",
                travelLayer: "readonly",
                cameraBeforeMaximize: "readonly",
                currentFeatures: "readonly",
                featureCode: "readonly",
                insidePolygon: "readonly",
                interiorPoint: "readonly",
            },
        },
    },
    {
        files: ["scripts/**/*.mjs", "tests/**/*.mjs", "vitest.config.mjs"],
        languageOptions: { sourceType: "module", globals: globals.node },
    },
];

