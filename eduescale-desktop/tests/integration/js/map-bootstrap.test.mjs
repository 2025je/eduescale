import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import vm from "node:vm";
import { test } from "vitest";
import { createMapContext, loadScripts } from "../../js/map-helpers.mjs";

test.each([false, true])("map bootstraps and controls styles (offline=%s)", async offline => {
    const context = createMapContext("map-styles.js");
    context.location = {search: offline ? "?offline=1" : ""};
    context.URLSearchParams = URLSearchParams;
    const events = new EventEmitter();
    const styleCallbacks = [];
    const styles = [];
    const schoolData = [];
    const modes = [];
    const errors = [];
    const restores = [];
    let rebuilds = 0;
    let resizes = 0;
    let initialStyle;
    const map = {
        addControl() {},
        getCanvas() { return { addEventListener() {} }; },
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
        getSource(id) {
            return id === "measure"
                ? { setData() {} }
                : { updateData(data) { schoolData.push(data); } };
        },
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
        Map: class { constructor(options) { initialStyle = options.style; return map; } },
        AttributionControl: class {},
        NavigationControl: class {},
        ScaleControl: class {},
        Popup: class {},
    };
    context.qt = { webChannelTransport: {} };
    context.QWebChannel = class {
        constructor(_transport, callback) {
            callback({ objects: { mapBridge: {
                reportMapError: message => errors.push(message),
                reportMeasure() {},
            } } });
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
    context.basemaps = {layers: () => [], namedFlavor: flavor => flavor};
    loadScripts(context, "map.js");
    await new Promise(resolve => setImmediate(resolve));

    assert.equal(vm.runInContext("typeof map", context), "undefined");
    assert.equal(vm.runInContext("typeof bridge", context), "undefined");
    assert.equal(vm.runInContext("typeof hierarchy", context), "undefined");
    assert.equal(vm.runInContext("typeof currentFeatures", context), "undefined");
    assert.equal(vm.runInContext("typeof selectedCodes", context), "undefined");
    context.resizeMap();
    assert.equal(resizes, 1);
    assert.deepEqual(errors, []);
    context.setMapStyle("invalid");
    assert.match(errors[0], /no es válido/);
    if (offline) {
        assert.equal(initialStyle.layers[0].id, "background");
        assert.equal(Object.keys(initialStyle.sources).length, 0);
        context.setMapStyle("bright");
        assert.match(errors[1], /modo offline/);
        assert.equal(styles.length, 0);
        context.setOfflineMapBase("eduescale-map://basemap");
        context.setMapStyle("pm-light");
        assert.equal(styles.length, 1);
        assert.match(styles[0].glyphs, /^eduescale-map:\/\//);
        return;
    }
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
