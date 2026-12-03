const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const vm = require("node:vm");
const { createMapContext, loadScripts } = require("./map-helpers.cjs");

test("map instance stays private while the latest style restores its layers", async () => {
    const context = createMapContext("map-styles.js");
    const events = new EventEmitter();
    const styleCallbacks = [];
    const styles = [];
    const schoolData = [];
    const modes = [];
    const errors = [];
    const restores = [];
    let rebuilds = 0;
    let resizes = 0;
    const map = {
        addControl() {},
        on(event, layerOrCallback, callback) {
            events.on(event, callback || layerOrCallback);
        },
        off: events.off.bind(events),
        once(event, callback) {
            if (event === "style.load")
                styleCallbacks.push(callback);
            else
                events.once(event, callback);
        },
        getSource() { return { updateData(data) { schoolData.push(data); } }; },
        setStyle(style) { styles.push(style); },
        resize() { resizes++; },
    };
    const boundary = {
        setHierarchy(value) { this.hierarchy = value; },
        restoreAfterStyle(isCurrent) { restores.push(isCurrent); },
    };
    const school = {
        features: [{ id: "school" }],
        mode: true,
        setSchoolMode(enabled) { modes.push(enabled); },
    };
    context.createBoundaryController = () => boundary;
    context.createSchoolLayer = () => school;
    context.createTravelLayer = () => ({});
    context.addBoundaryLayers = () => { rebuilds++; };
    context.maplibregl = {
        Map: class { constructor() { return map; } },
        AttributionControl: class {},
        NavigationControl: class {},
        Popup: class {},
    };
    context.qt = { webChannelTransport: {} };
    context.QWebChannel = class {
        constructor(_transport, callback) {
            callback({ objects: { mapBridge: { reportMapError: message => errors.push(message) } } });
        }
    };
    context.fetch = async () => ({
        ok: true,
        arrayBuffer: async () => new ArrayBuffer(0),
        json: async () => ({
            metadata: { department_count: 25, province_count: 196, district_count: 1892 },
            departments: { features: Array(25).fill({}) },
            provinces: { features: Array(196).fill({}) },
            districts: { features: Array(1892).fill({}) },
        }),
    });
    context.maplibregl.addProtocol = () => {};
    context.pmtiles = {
        Protocol: class { constructor() { this.tile = () => {}; } add() {} },
        PMTiles: class {},
    };
    loadScripts(context, "map.js");
    await new Promise(resolve => setImmediate(resolve));

    assert.equal(vm.runInContext("typeof map", context), "undefined");
    assert.equal(vm.runInContext("typeof bridge", context), "undefined");
    assert.equal(vm.runInContext("typeof hierarchy", context), "undefined");
    assert.equal(vm.runInContext("typeof currentFeatures", context), "undefined");
    assert.equal(vm.runInContext("typeof selectedCodes", context), "undefined");
    context.resizeMap();
    assert.equal(resizes, 1);
    context.setMapStyle("invalid");
    assert.match(errors[0], /no es válido/);
    context.setMapStyle("bright");
    context.setMapStyle("dark");
    styleCallbacks[0]();
    assert.equal(rebuilds, 0);
    styleCallbacks[1]();
    assert.equal(rebuilds, 1);
    assert.equal(styles.length, 2);
    assert.equal(schoolData[0].add[0].id, "school");
    assert.deepEqual(modes, [true]);
    assert.equal(restores[0](), true);
    context.setMapStyle("osm");
    assert.equal(restores[0](), false);
});
