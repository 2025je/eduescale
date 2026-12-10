import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import vm from "node:vm";
import { test } from "vitest";
import { bind, createMapContext } from "../../js/map-helpers.mjs";

function setup() {
    const context = createMapContext("map-boundaries.js", "map-travel.js");
    const events = new EventEmitter();
    const data = [];
    const reports = [];
    const timers = new Map();
    const canvas = { style: { cursor: "" } };
    const sources = new Map([
        ["travel-area", { setData(value) { data.push(value); } }],
        ["travel-road-area", { setData(value) { data.push(value); } }],
        ["travel-road-circle", { setData(value) { data.push(value); } }],
        ["travel-road-radius", { setData(value) { data.push(value); } }],
    ]);
    let timerId = 0;
    let repaints = 0;
    context.setTimeout = callback => {
        timers.set(++timerId, callback);
        return timerId;
    };
    context.clearTimeout = id => timers.delete(id);
    bind(context, {
        map: {
            getSource(id) { return sources.get(id); },
            getCanvas() { return canvas; },
            on: events.on.bind(events),
            off: events.off.bind(events),
            once: events.once.bind(events),
            triggerRepaint() { repaints++; },
        },
        bridge: {
            reportTravelAreaRendered(...args) { reports.push(args); },
        },
    });
    return {
        context, travel: vm.runInContext("travelLayer", context),
        data, events, reports, sources, timers, canvas,
        repaintCount: () => repaints,
    };
}

test("travel area reports a missing map source and clears existing data", () => {
    const { context, data, reports, sources } = setup();
    const area = { type: "Feature", geometry: null };
    sources.delete("travel-road-area");
    context.setTravelArea(area, 42, "road");
    assert.deepEqual(reports, [[42, 0, "Capa del mapa no disponible."]]);
    context.setTravelArea(area, null, "road-circle");
    assert.equal(data[0], area);
    context.setTravelArea(null, null, "road-circle");
    assert.equal(data[1].type, "FeatureCollection");
    assert.equal(data[1].features.length, 0);
});

test("the five-kilometer radius is independent and can be cleared", () => {
    const { context, travel, data } = setup();
    const radius = { type: "Feature", geometry: null };
    context.setTravelArea(radius, null, "road-radius");
    assert.equal(travel.roadRadius, radius);
    assert.equal(data.at(-1), radius);
    context.setTravelArea(null, null, "road-radius");
    assert.equal(travel.roadRadius, null);
    assert.equal(data.at(-1).features.length, 0);
});

test("moving the origin clears old areas and rejects delayed updates", () => {
    const { context, travel, data } = setup();
    const origins = [];
    context.maplibregl = {
        Marker: class {
            setLngLat(coordinates) { this.coordinates = coordinates; return this; }
            addTo() { return this; }
            on() { return this; }
        },
    };
    context.fixture.bridge.setTravelOriginFromWeb = (...args) => origins.push(args);
    travel.setOrigin([-77, -12], "A");
    const first = origins[0][3];
    context.setTravelArea({ id: "A-straight" }, null, "", first);
    context.setTravelArea({ id: "A" }, null, "road", first);
    context.setTravelArea({ id: "A-circle" }, null, "road-circle", first);
    context.setTravelArea({ id: "A-radius" }, null, "road-radius", first);
    travel.setOrigin([-73, -4], "B");
    const second = origins[1][3];
    assert.equal(travel.area, null);
    assert.equal(travel.roadArea, null);
    assert.equal(travel.roadCircle, null);
    assert.equal(travel.roadRadius, null);
    assert.notEqual(first, second);
    const afterClear = data.length;
    context.setTravelArea({ id: "stale" }, null, "road", first);
    context.setTravelArea(null, null, "road", first);
    assert.equal(travel.roadArea, null);
    assert.equal(data.length, afterClear);
    context.setTravelArea({ id: "B" }, null, "road", second);
    context.setTravelArea(null, null, "road", first);
    assert.equal(travel.roadArea.id, "B");
});

test("travel rendering reports only after the requested source and render", () => {
    const { context, events, reports, timers, repaintCount } = setup();
    context.setTravelArea({ type: "Feature" }, 7, "road");
    events.emit("sourcedata", { sourceId: "travel-area", isSourceLoaded: true });
    events.emit("sourcedata", { sourceId: "travel-road-area", isSourceLoaded: false });
    assert.equal(repaintCount(), 0);
    assert.equal(reports.length, 0);
    events.emit("sourcedata", { sourceId: "travel-road-area", isSourceLoaded: true });
    assert.equal(repaintCount(), 1);
    events.emit("render");
    assert.equal(reports.length, 1);
    assert.equal(reports[0][0], 7);
    assert.ok(reports[0][1] >= 0);
    assert.equal(reports[0][2], "");
    assert.equal(timers.size, 0);
    assert.equal(events.listenerCount("render"), 0);
    assert.equal(events.listenerCount("sourcedata"), 0);
});

test("new travel requests cancel old measurements and report timeouts", () => {
    const { context, events, reports, timers } = setup();
    context.setTravelArea({ id: 1 }, 1, "road");
    const oldTimeout = [...timers.values()][0];
    context.setTravelArea({ id: 2 }, 2, "road");
    oldTimeout();
    assert.equal(reports.length, 0);
    assert.equal(timers.size, 1);
    [...timers.values()][0]();
    assert.equal(reports.length, 1);
    assert.equal(reports[0][0], 2);
    assert.match(reports[0][2], /no terminó de dibujar/);
    assert.equal(timers.size, 0);
    assert.equal(events.listenerCount("sourcedata"), 0);
});

test("changing a travel source during rendering reports an error", () => {
    const { context, events, reports, sources, timers } = setup();
    context.setTravelArea({ id: 1 }, 9, "road");
    sources.set("travel-road-area", { setData() {} });
    events.emit("sourcedata", { sourceId: "travel-road-area", isSourceLoaded: true });
    assert.equal(reports[0][0], 9);
    assert.match(reports[0][2], /cambió durante el dibujo/);
    assert.equal(timers.size, 0);
    assert.equal(events.listenerCount("sourcedata"), 0);
});

test("district lookup requires province data and resolves the matching district", async () => {
    const { context, travel } = setup();
    await assert.rejects(travel.findDistrictAtPoint([2, 2]), /provincias/);
    const ring = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]];
    const feature = {
        properties: { code: "0101" },
        geometry: { type: "Polygon", coordinates: [ring] },
    };
    const district = {
        properties: { district: "A" },
        geometry: { type: "Polygon", coordinates: [ring] },
    };
    bind(context, { hierarchy: { provinces: { features: [feature] } } });
    const requests = [];
    context.getVisibleFeatures = async (level, codes) => {
        requests.push([level, Array.from(codes)]);
        return [district];
    };
    assert.equal(await travel.findDistrictAtPoint([2, 2]), district);
    assert.deepEqual(requests, [["district", ["0101"]]]);
    assert.equal(await travel.findDistrictAtPoint([20, 20]), null);
    assert.equal(requests.length, 1);
});

test("only the latest origin lookup can update the district", async () => {
    const { context, travel, canvas } = setup();
    const lookups = [];
    const origins = [];
    const districts = [];
    const errors = [];
    const bridge = context.fixture.bridge;
    let removed = false;
    let marker;
    context.maplibregl = {
        Marker: class {
            constructor() { marker = this; }
            setLngLat(coordinates) { this.coordinates = coordinates; return this; }
            addTo() { return this; }
            on(_event, callback) { this.dragEnd = callback; return this; }
            getLngLat() { return {lng: this.coordinates[0], lat: this.coordinates[1]}; }
            remove() { removed = true; }
        },
    };
    const ring = [[-100, -30], [-60, -30], [-60, 0], [-100, 0], [-100, -30]];
    bind(context, { hierarchy: { provinces: { features: [{
        properties: { code: "0101" },
        geometry: { type: "Polygon", coordinates: [ring] },
    }] } } });
    context.getVisibleFeatures = () => new Promise((resolve, reject) => {
        lookups.push({ resolve, reject });
    });
    bridge.setTravelOriginFromWeb = (...args) => origins.push(args);
    bridge.setTravelOriginDistrictFromWeb = name => districts.push(name);
    bridge.reportTravelError = error => errors.push(error);

    context.pickTravelOrigin("point");
    assert.equal(canvas.style.cursor, "crosshair");
    travel.setOrigin([-77, -12]);
    marker.setLngLat([-78, -13]);
    marker.dragEnd();
    lookups[1].resolve([{
        properties: { district: "B", province: "P", department: "D" },
        geometry: { type: "Polygon", coordinates: [ring] },
    }]);
    await new Promise(resolve => setImmediate(resolve));
    lookups[0].reject(new Error("obsolete"));
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(origins, [[-12, -77, "", 1], [-13, -78, "", 2]]);
    assert.deepEqual(districts, ["B · P · D"]);
    assert.deepEqual(errors, []);

    travel.setOrigin([-79, -14]);
    context.setTravelEnabled(false);
    lookups[2].resolve([]);
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual(districts, ["B · P · D"]);
    assert.equal(removed, true);
    assert.equal(canvas.style.cursor, "");
});

test("origin lookup errors are reported to the bridge", async () => {
    const { context, travel } = setup();
    const errors = [];
    const bridge = context.fixture.bridge;
    context.maplibregl = {
        Marker: class {
            setLngLat() { return this; }
            addTo() { return this; }
            on() { return this; }
        },
    };
    bind(context, { hierarchy: { provinces: { features: [{
        properties: { code: "0101" },
        geometry: { type: "Polygon", coordinates: [[
            [-100, -30], [-60, -30], [-60, 0], [-100, 0], [-100, -30],
        ]] },
    }] } } });
    context.getVisibleFeatures = () => Promise.reject(new Error("sin datos"));
    bridge.setTravelOriginFromWeb = () => {};
    bridge.reportTravelError = error => errors.push(error);
    travel.setOrigin([-77, -12]);
    await new Promise(resolve => setImmediate(resolve));
    assert.match(errors[0], /sin datos/);
});

test("travel state is private", () => {
    const { context, travel } = setup();
    assert.equal(vm.runInContext("typeof travelState", context), "undefined");
    assert.equal(Object.isFrozen(travel), true);
});
