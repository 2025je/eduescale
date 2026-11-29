const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const assets = path.join(__dirname, "../../eduescale/gui/assets/maplibre");

function createMapContext(...scripts) {
    const context = vm.createContext({
        addEventListener() {},
        clearTimeout,
        performance,
        setTimeout,
    });
    context.window = context;
    for (const script of ["map-state.js", ...scripts]) {
        vm.runInContext(
            fs.readFileSync(path.join(assets, script), "utf8"),
            context,
            { filename: script },
        );
    }
    return context;
}

function bind(context, values) {
    context.fixture = values;
    for (const name of Object.keys(values))
        vm.runInContext(`${name} = fixture.${name}`, context);
}

module.exports = { bind, createMapContext };
