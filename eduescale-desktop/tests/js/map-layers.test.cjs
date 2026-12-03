const { test } = require("node:test");
const assert = require("node:assert/strict");
const { bind, createMapContext } = require("./map-helpers.cjs");

test("rebuilding layers preserves travel areas, clustering and visibility", () => {
    const context = createMapContext(
        "map-boundaries.js", "map-layers.js", "map-schools.js", "map-travel.js"
    );
    const area = { type: "Feature", id: "area" };
    const road = { type: "Feature", id: "road" };
    const circle = { type: "Feature", id: "circle" };
    const sources = new Map();
    const layers = [];
    const hidden = [];
    bind(context, {
        hierarchy: { departments: { features: [] } },
        map: {
            getSource() { return null; },
            getStyle() { return { layers: [{ id: "base-label", type: "symbol" }, { id: "base", type: "raster" }] }; },
            setLayoutProperty(...args) { hidden.push(args); },
            addSource(id, source) { sources.set(id, source); },
            addLayer(layer) { layers.push(layer); },
            moveLayer() {},
        },
    });

    context.setTravelArea(area);
    context.setTravelArea(road, null, "road");
    context.setTravelArea(circle, null, "road-circle");
    context.setSchoolClustering(true);
    context.setSchoolOverlay(true);
    context.addBoundaryLayers(
        context.testState.map, context.boundaryController, context.schoolLayer, context.travelLayer
    );
    assert.deepEqual(hidden, [["base-label", "visibility", "none"]]);
    assert.equal(sources.get("travel-area").data, area);
    assert.equal(sources.get("travel-road-area").data, road);
    assert.equal(sources.get("travel-road-circle").data, circle);
    assert.equal(sources.get("schools-live").cluster, true);
    const schoolLayers = layers.filter(layer => layer.id.startsWith("school-"));
    assert.equal(schoolLayers.length, 4);
    assert.ok(schoolLayers.every(layer => layer.layout.visibility === "visible"));
    assert.ok(layers.findIndex(layer => layer.id === "travel-area-fill")
        < layers.findIndex(layer => layer.id === "school-points"));
});
