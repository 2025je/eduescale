import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const assets = path.join(
    path.dirname(fileURLToPath(import.meta.url)), "../../eduescale/gui/assets/maplibre"
);
const generated = process.env.EDUESCALE_MAP_BUILD_DIR || path.join(
    path.dirname(fileURLToPath(import.meta.url)), "../../.map-build"
);

export function createMapContext(...scripts) {
    const context = vm.createContext({
        addEventListener() {},
        clearTimeout,
        document: {
            createElement: () => ({
                getContext: () => new Proxy({ getImageData: () => ({}) }, {
                    get: (target, key) => key in target ? target[key] : () => {},
                    set: () => true,
                }),
            }),
        },
        performance,
        setTimeout,
    });
    context.window = context;
    loadScripts(context, "vendor/turf/eduescale-geo.js");
    loadScripts(context, ...scripts);
    context.testState = { map: null, bridge: null, hierarchy: null };
    if (context.createBoundaryController) {
        const controller = context.createBoundaryController(
            () => context.testState.map,
            () => context.testState.bridge,
            () => context.travelLayer,
            error => { throw error; },
        );
        context.boundaryController = controller;
        for (const name of [
            "featureCode", "normalizeFeatures", "getVisibleFeatures", "polygons",
            "insidePolygon", "interiorPoint", "setSelectedCodes", "setMapView",
            "selectBoundary",
        ]) {
            context[name] = controller[name];
        }
    }
    if (context.createSchoolLayer) {
        context.schoolLayer = context.createSchoolLayer(
            () => context.testState.map, () => context.testState.bridge,
        );
        for (const name of [
            "appendSchoolLocations", "fitSchoolFeatures", "clearSchoolLocations",
            "setSchoolMode", "setSchoolOverlay", "setSchoolsVisible", "setSchoolClustering",
        ]) {
            context[name] = context.schoolLayer[name];
        }
    }
    if (context.createTravelLayer) {
        const boundaries = {
            get provinces() {
                return context.testState.hierarchy && context.testState.hierarchy.provinces;
            },
            polygons: (...args) => context.polygons(...args),
            insidePolygon: (...args) => context.insidePolygon(...args),
            getVisibleFeatures: (...args) => context.getVisibleFeatures(...args),
        };
        context.travelLayer = context.createTravelLayer(
            () => context.testState.map, () => context.testState.bridge, boundaries,
        );
        for (const name of ["pickTravelOrigin", "setTravelEnabled", "setTravelArea"])
            context[name] = context.travelLayer[name];
    }
    return context;
}

export function loadScripts(context, ...scripts) {
    for (const script of scripts) {
        const scriptPath = script === "vendor/turf/eduescale-geo.js"
            ? path.join(generated, "eduescale-geo.js")
            : script.startsWith("vendor/")
                ? path.join(assets, script)
                : path.join(generated, "generated", script);
        vm.runInContext(
            fs.readFileSync(scriptPath, "utf8"),
            context,
            { filename: scriptPath },
        );
    }
}

export function bind(context, values) {
    context.fixture = values;
    for (const [name, value] of Object.entries(values)) {
        if (name === "map" || name === "bridge" || name === "hierarchy") {
            context.testState[name] = value;
            if (name === "hierarchy" && context.boundaryController)
                context.boundaryController.setHierarchy(value);
        } else {
            vm.runInContext(`${name} = fixture[${JSON.stringify(name)}]`, context);
        }
    }
}
