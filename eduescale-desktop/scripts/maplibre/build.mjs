import { build } from "esbuild";
import { fileURLToPath } from "node:url";

const assets = fileURLToPath(
    new URL("../../eduescale/gui/assets/maplibre/", import.meta.url)
);
const sourcesDir = `${assets}src/`;
const generatedDir = process.argv[2] ?? fileURLToPath(
    new URL("../../.map-build/generated/", import.meta.url)
);
const sources = [
    "map-styles.ts",
    "map-boundaries.ts",
    "map-layers.ts",
    "map-schools.ts",
    "map-travel.ts",
    "map.ts",
].map(name => `${sourcesDir}${name}`);

await build({
    entryPoints: sources,
    outdir: generatedDir,
    outbase: sourcesDir,
    bundle: false,
    platform: "browser",
    target: "chrome108",
});
