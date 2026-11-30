const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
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

test("navigation controllers isolate hierarchy, selections, requests and style restoration", async () => {
    const context = createMapContext("map-boundaries.js");
    let resolveDistricts;
    context.fetch = () => new Promise(resolve => { resolveDistricts = resolve; });
    context.maplibregl = {
        LngLatBounds: class {
            extend() {}
            isEmpty() { return false; }
        },
    };
    const feature = code => ({
        properties: { code, name: code },
        geometry: { type: "Polygon", coordinates: [square(0, 1)] },
    });
    function fixture(code) {
        const events = new EventEmitter();
        const data = [];
        const states = [];
        const selections = [];
        const ready = [];
        const source = { setData(value) { data.push(value); } };
        const map = {
            on: events.on.bind(events),
            off: events.off.bind(events),
            once: events.once.bind(events),
            getSource: () => source,
            setFeatureState: (id, state) => states.push([id.id, state.selected]),
            resize() {},
            cameraForBounds: () => ({ zoom: 3 }),
            easeTo: () => events.emit("moveend"),
            getZoom: () => 3,
            getMinZoom: () => 1,
            getBounds: () => ({ toArray: () => [[0, 0], [1, 1]] }),
        };
        const bridge = {
            reportMapReady: (...args) => ready.push(args),
            setSelectionFromWeb: (level, codes) => selections.push([level, JSON.parse(codes)]),
        };
        const controller = context.createBoundaryController(
            () => map, () => bridge, () => ({ enabled: false }),
            error => { throw error; },
        );
        controller.setHierarchy({
            departments: { features: [feature(code)] },
            provinces: { features: [] },
        });
        return { controller, events, data, states, selections, ready };
    }
    const first = fixture("01");
    const second = fixture("02");
    const flush = () => new Promise(resolve => setImmediate(resolve));
    const loaded = target => target.events.emit("sourcedata", {
        sourceId: "boundaries", isSourceLoaded: true,
    });

    first.controller.setMapView("district", ["0101"], [], 1);
    first.controller.setMapView("department", [], ["01"], 2);
    second.controller.setMapView("department", [], ["02"], 1);
    await flush();
    loaded(first);
    loaded(second);
    resolveDistricts({
        ok: true,
        json: async () => ({
            type: "FeatureCollection",
            features: Array.from({ length: 1892 }, () => ({
                properties: { ubigeo: "010101", district: "Distrito" },
            })),
        }),
    });
    await flush();

    assert.deepEqual(first.data.map(value => value.features[0].properties.mapId), ["01"]);
    assert.deepEqual(second.data.map(value => value.features[0].properties.mapId), ["02"]);
    assert.equal(first.ready[0][2], 2);
    assert.equal(second.ready[0][2], 1);
    first.controller.selectBoundary("01");
    assert.deepEqual(first.selections, [["department", []]]);
    assert.deepEqual(second.selections, []);
    assert.deepEqual(second.states, [["02", true]]);

    first.controller.setSelectedCodes(["01"]);
    second.controller.setSelectedCodes([]);
    first.controller.restoreAfterStyle(() => true);
    second.controller.restoreAfterStyle(() => true);
    loaded(first);
    loaded(second);
    assert.deepEqual(first.states.at(-1), ["01", true]);
    assert.deepEqual(second.states.at(-1), ["02", false]);
    assert.equal(first.data.at(-1).features[0].properties.mapId, "01");
    assert.equal(second.data.at(-1).features[0].properties.mapId, "02");
});
