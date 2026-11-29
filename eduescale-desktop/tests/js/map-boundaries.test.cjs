const { test } = require("node:test");
const assert = require("node:assert/strict");
const { bind, createMapContext } = require("./map-helpers.cjs");

const square = (min, max) => [
    [min, min], [max, min], [max, max], [min, max], [min, min],
];

test("polygon containment excludes holes and handles multipolygons", () => {
    const context = createMapContext("map-boundaries.js");
    const polygon = [square(0, 10), square(4, 6)];
    assert.equal(context.insidePolygon([1, 1], polygon), true);
    assert.equal(context.insidePolygon([5, 5], polygon), false);
    assert.equal(context.insidePolygon([20, 20], polygon), false);

    const geometry = { type: "MultiPolygon", coordinates: [polygon, [square(20, 30)]] };
    const point = context.interiorPoint(geometry);
    assert.ok(context.polygons(geometry).some(part => context.insidePolygon(point, part)));
    assert.equal(context.interiorPoint({ type: "Point", coordinates: [0, 0] }), null);
});

test("normalizing district features preserves the input and leading zeroes", () => {
    const context = createMapContext("map-boundaries.js");
    const feature = {
        type: "Feature",
        properties: { ubigeo: "010101", district: "Distrito" },
        geometry: null,
    };
    const [result] = context.normalizeFeatures([feature], "district");
    assert.equal(result.properties.mapId, "010101");
    assert.equal(result.properties.provinceCode, "0101");
    assert.equal(result.properties.mapLabel, "Distrito");
    assert.equal(feature.properties.mapId, undefined);
});

test("visible provinces are filtered by their selected departments", async () => {
    const context = createMapContext("map-boundaries.js");
    bind(context, {
        hierarchy: {
            provinces: {
                features: [
                    { properties: { code: "0101", departmentCode: "01", name: "A" } },
                    { properties: { code: "0201", departmentCode: "02", name: "B" } },
                ],
            },
        },
    });
    const features = await context.getVisibleFeatures("province", ["01"]);
    assert.deepEqual(Array.from(features, feature => feature.properties.mapId), ["0101"]);
    await assert.rejects(context.getVisibleFeatures("unknown", []), /desconocido/);
});

test("district loading is shared and a failed fetch can be retried", async () => {
    const context = createMapContext("map-boundaries.js");
    let calls = 0;
    context.fetch = async () => {
        calls++;
        if (calls === 1)
            return { ok: false };
        return {
            ok: true,
            json: async () => ({
                type: "FeatureCollection",
                features: Array.from({ length: 1892 }, (_, index) => ({
                    properties: {
                        ubigeo: index === 0 ? "010101" : "020101",
                        district: "Distrito",
                    },
                })),
            }),
        };
    };
    await assert.rejects(context.getVisibleFeatures("district", ["0101"]), /leer/);
    const [first, second] = await Promise.all([
        context.getVisibleFeatures("district", ["0101"]),
        context.getVisibleFeatures("district", ["0101"]),
    ]);
    assert.equal(calls, 2);
    assert.equal(first.length, 1);
    assert.equal(second[0].properties.mapId, "010101");
});
