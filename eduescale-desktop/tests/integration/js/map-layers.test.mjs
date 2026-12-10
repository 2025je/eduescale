import assert from "node:assert/strict";
import { test } from "vitest";
import { bind, createMapContext } from "../../js/map-helpers.mjs";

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
        bridge: {
            setTravelOriginFromWeb() {},
            setTravelOriginCriterionFromWeb() {},
        },
        map: {
            getSource() { return null; },
            getStyle() { return { layers: [{ id: "base-label", type: "symbol" }, { id: "base", type: "raster" }] }; },
            setLayoutProperty(...args) { hidden.push(args); },
            addSource(id, source) { sources.set(id, source); },
            addLayer(layer) { layers.push(layer); },
            moveLayer() {},
            hasImage() { return false; },
            addImage() {},
            getLayer() { return null; },
        },
    });

    context.travelLayer.setOrigin([-77, -12], "A");
    context.setTravelArea(area);
    context.setTravelArea(road, null, "road");
    context.setTravelArea(circle, null, "road-circle");
    context.setTravelArea({ type: "Feature" }, null, "road-radius");
    const radius = context.travelLayer.roadRadius;
    assert.equal(radius.geometry.type, "Polygon");
    context.setSchoolClustering(true);
    context.setSchoolOverlay(true);
    context.addBoundaryLayers(
        context.testState.map, context.boundaryController, context.schoolLayer, context.travelLayer
    );
    assert.deepEqual(hidden, [["base-label", "visibility", "none"]]);
    assert.equal(sources.get("travel-area").data, area);
    assert.equal(sources.get("travel-road-area").data, road);
    assert.equal(sources.get("travel-road-circle").data, circle);
    assert.equal(sources.get("travel-road-radius").data, radius);
    assert.equal(layers.find(layer => layer.id === "travel-road-radius-outline").paint["line-color"], "#222222");
    assert.deepEqual(
        Array.from(layers.find(layer => layer.id === "travel-road-area-fill").paint["fill-color"].slice(2, 10)),
        [1, "#1A9850", 2, "#B6DB6C", 3, "#FDAE61", 4, "#D7191C"]
    );
    assert.equal(sources.get("schools-live").cluster, true);
    const schoolLayers = layers.filter(layer => layer.id.startsWith("school-"));
    assert.equal(schoolLayers.length, 7);
    assert.equal(schoolLayers.find(layer => layer.id === "school-heat").layout.visibility, "none");
    assert.ok(schoolLayers.filter(layer => layer.id !== "school-heat")
        .every(layer => layer.layout.visibility === "visible"));
    assert.ok(layers.findIndex(layer => layer.id === "travel-area-fill")
        < layers.findIndex(layer => layer.id === "school-points"));
});
