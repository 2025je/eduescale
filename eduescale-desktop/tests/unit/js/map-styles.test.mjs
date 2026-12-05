import assert from "node:assert/strict";
import { test } from "vitest";
import { createMapContext } from "../../js/map-helpers.mjs";

test("style URLs pass through and raster styles retain tiles and attribution", () => {
    const context = createMapContext("map-styles.js");
    const remote = { type: "style", url: "https://example.test/style.json" };
    assert.equal(context.mapStyleDefinition(remote), remote.url);

    const raster = {
        type: "raster",
        tiles: ["https://example.test/{z}/{x}/{y}.png"],
        attribution: "Test provider",
    };
    const style = context.mapStyleDefinition(raster);
    assert.equal(style.version, 8);
    assert.equal(style.sources.basemap.type, "raster");
    assert.equal(style.sources.basemap.tiles[0], raster.tiles[0]);
    assert.equal(style.sources.basemap.attribution, raster.attribution);
    assert.equal(style.layers[0].source, "basemap");
});
