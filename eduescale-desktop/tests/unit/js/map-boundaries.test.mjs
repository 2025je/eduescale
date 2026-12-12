import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { test } from "vitest";
import { bind, createMapContext } from "../../js/map-helpers.mjs";

const square = (min, max) => [
    [min, min], [max, min], [max, max], [min, max], [min, min],
];

test("place search ignores accents and case and ranks prefixes first", () => {
    const context = createMapContext("map-boundaries.js");
    const controller = context.createBoundaryController(
        () => null, () => null, () => ({}), error => { throw error; },
    );
    const geometry = { type: "Polygon", coordinates: [square(0, 1)] };
    controller.setHierarchy({
        departments: { features: [{ properties: { code: "15", name: "LIMA" }, geometry }] },
        provinces: { features: [{ properties: { code: "1501", name: "LIMA", department: "LIMA" }, geometry }] },
        districts: { features: [
            { properties: { ubigeo: "150101", district: "SAN MARTÍN DE PORRES", province: "LIMA", department: "LIMA" }, geometry },
            { properties: { ubigeo: "150102", district: "LIMATAMBO", province: "LIMA", department: "LIMA" }, geometry },
        ] },
    });
    const results = controller.searchPlaces("lima");
    assert.deepEqual(results.map(item => item.level).join(), "department,province,district");
    assert.equal(controller.searchPlaces("martin de").at(0).code, "150101");
    const candidates = controller.searchCandidates();
    assert.equal(candidates.length, 4);
    assert.equal(candidates.find(item => item.code === "150101").label, "SAN MARTÍN DE PORRES");
    assert.equal(controller.searchPlaces("  ").length, 0);
    assert.equal(controller.focusPlace("district", "999999"), false);
});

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

test("district features come from the shared index and are filtered by province", async () => {
    const context = createMapContext("map-boundaries.js");
    bind(context, {
        hierarchy: {
            districts: {
                features: [
                    { properties: { ubigeo: "010101", district: "Distrito" } },
                    { properties: { ubigeo: "020101", district: "Otro" } },
                ],
            },
        },
    });
    const features = await context.getVisibleFeatures("district", ["0101"]);
    assert.equal(features.length, 1);
    assert.equal(features[0].properties.mapId, "010101");
    assert.equal((await context.getVisibleFeatures("district", [])).length, 2);
});

test("navigation controllers isolate hierarchy, selections, requests and style restoration", async () => {
    const context = createMapContext("map-boundaries.js");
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
        const filters = [];
        const states = [];
        const selections = [];
        const ready = [];
        const map = {
            on: events.on.bind(events),
            off: events.off.bind(events),
            once: events.once.bind(events),
            getSource: () => ({}),
            getLayer: () => ({}),
            setFilter: (id, filter) => filters.push([id, filter]),
            removeFeatureState() {},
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
            districts: { features: [] },
        });
        return { controller, filters, states, selections, ready };
    }
    const first = fixture("01");
    const second = fixture("02");
    const flush = () => new Promise(resolve => setImmediate(resolve));

    first.controller.setMapView("district", ["0101"], [], 1);
    first.controller.setMapView("department", [], ["01"], 2);
    second.controller.setMapView("department", [], ["02"], 1);
    await flush();

    assert.equal(JSON.stringify(first.filters[0][1]), '["in",["get","mapId"],["literal",["01"]]]');
    assert.equal(JSON.stringify(second.filters[0][1]), '["in",["get","mapId"],["literal",["02"]]]');
    assert.equal(first.ready.length, 1);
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
    assert.deepEqual(first.states.at(-1), ["01", true]);
    assert.deepEqual(second.states.at(-1), ["02", false]);
    assert.equal(JSON.stringify(first.filters.at(-1)[1]), JSON.stringify(["all", ["in", ["get", "mapId"], ["literal", ["01"]]], ["==", ["get", "mapLevel"], "district"]]));
});
