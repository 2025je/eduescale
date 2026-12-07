import { build } from "esbuild";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../..", import.meta.url));

await build({
    entryPoints: [`${root}/scripts/geo/entry.mjs`],
    outfile: process.argv[2] ?? `${root}/.map-build/eduescale-geo.js`,
    bundle: true,
    format: "iife",
    globalName: "EduescaleGeo",
    minify: true,
    target: "chrome108",
    legalComments: "none",
    banner: { js: "/* Turf.js (MIT) bundle: bbox, booleanIntersects, booleanPointInPolygon */" },
});
