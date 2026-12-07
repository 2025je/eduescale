import { build } from "esbuild";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../..", import.meta.url));

await build({
    entryPoints: [`${root}/scripts/geo/entry.mjs`],
    outfile: `${root}/eduescale/gui/assets/maplibre/vendor/turf/eduescale-geo.js`,
    bundle: true,
    format: "iife",
    globalName: "EduescaleGeo",
    minify: true,
    target: "chrome108",
    legalComments: "none",
    banner: { js: "/* Turf.js (MIT) bundle: bbox, booleanIntersects, booleanPointInPolygon */" },
});
