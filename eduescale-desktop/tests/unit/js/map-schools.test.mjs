import assert from "node:assert/strict";
import vm from "node:vm";
import { test } from "vitest";
import { bind, createMapContext } from "../../js/map-helpers.mjs";

function setup() {
    const context = createMapContext("map-schools.js");
    const updates = [];
    const layouts = [];
    const clusterOptions = [];
    const canvas = { style: { cursor: "" } };
    const source = {
        updateData(update) { updates.push(update); },
        setClusterOptions(options) { clusterOptions.push(options); },
    };
    bind(context, {
        map: {
            getSource(id) { return id === "schools-live" ? source : null; },
            getCanvas() { return canvas; },
            setLayoutProperty(...args) { layouts.push(args); },
        },
    });
    context.schoolLayer.markReady();
    return { context, updates, layouts, clusterOptions, canvas };
}

test("school locations reject invalid coordinates and duplicates", () => {
    const { context, updates } = setup();
    const valid = { schoolId: "001", longitud: -77, latitud: -12 };
    context.appendSchoolLocations([
        valid, valid, null,
        { schoolId: "", longitud: 0, latitud: 0 },
        { schoolId: "bad-longitude", longitud: 181, latitud: 0 },
        { schoolId: "bad-latitude", longitud: 0, latitud: -91 },
        { schoolId: "not-finite", longitud: NaN, latitud: 0 },
    ]);
    assert.equal(updates.length, 1);
    assert.equal(updates[0].add.length, 1);
    assert.equal(updates[0].add[0].properties.gestionTipo, "desconocida");
    assert.deepEqual(Array.from(updates[0].add[0].geometry.coordinates), [-77, -12]);
    context.appendSchoolLocations([valid]);
    assert.equal(updates.length, 1);

    context.clearSchoolLocations();
    assert.equal(updates[1].removeAll, true);
    context.appendSchoolLocations([valid]);
    assert.equal(updates[2].add.length, 1);
});

test("school locations update classification without duplicating markers", () => {
    const { context, updates } = setup();
    const point = {
        schoolId: "001", longitud: -77, latitud: -12,
        gestionTipo: "publica", nivelGlifos: "P",
    };
    context.appendSchoolLocations([point]);
    context.appendSchoolLocations([{
        ...point, gestionTipo: "mixta", nivelGlifos: "P · S",
    }]);
    assert.equal(context.schoolLayer.features.length, 1);
    assert.equal(context.schoolLayer.features[0].properties.gestionTipo, "mixta");
    assert.equal(context.schoolLayer.features[0].properties.nivelGlifos, "P · S");
    assert.equal(updates[1].update[0].id, "001");
    assert.deepEqual(
        Array.from(updates[1].update[0].addOrUpdateProperties, property => [property.key, property.value]),
        [["gestionTipo", "mixta"], ["nivelGlifos", "P · S"]],
    );
});

test("school locations are removed incrementally and can be added again", () => {
    const { context, updates } = setup();
    const first = { schoolId: "001", longitud: -77, latitud: -12 };
    const second = { schoolId: "002", longitud: -76, latitud: -12 };
    context.appendSchoolLocations([first, second]);
    context.schoolLayer.removeSchoolLocations(["001"]);
    assert.deepEqual(Array.from(updates[1].remove), ["001"]);
    assert.deepEqual(Array.from(context.schoolLayer.features, feature => feature.id), ["002"]);
    context.appendSchoolLocations([first]);
    assert.equal(context.schoolLayer.features.length, 2);
    assert.equal(updates[2].add[0].id, "001");
});

test("school state is private and its feature list cannot be changed externally", () => {
    const { context } = setup();
    context.appendSchoolLocations([{ schoolId: "001", longitud: -77, latitud: -12 }]);
    assert.equal(vm.runInContext("typeof schoolState", context), "undefined");
    vm.runInContext("schoolLayer.features.pop()", context);
    assert.equal(vm.runInContext("schoolLayer.features.length", context), 1);
    assert.equal(vm.runInContext("Object.isFrozen(schoolLayer)", context), true);
});

test("overlay and visibility settings update all school layers", () => {
    const { context, layouts, canvas } = setup();
    context.setSchoolOverlay(true);
    assert.equal(layouts.length, 4);
    assert.ok(layouts.every(([id, property, value]) =>
        id.startsWith("school-") && property === "visibility" && value === "visible"
    ));
    layouts.length = 0;
    canvas.style.cursor = "pointer";
    context.setSchoolsVisible(false);
    assert.ok(layouts.every(([, , value]) => value === "none"));
    assert.equal(canvas.style.cursor, "");
    layouts.length = 0;
    context.setSchoolsVisible(true);
    assert.ok(layouts.every(([, , value]) => value === "visible"));
});

test("school clustering updates the live source", () => {
    const { context, clusterOptions } = setup();
    context.setSchoolClustering(true);
    context.setSchoolClustering(false);
    assert.deepEqual(clusterOptions.map(options => options.cluster), [true, false]);
});
