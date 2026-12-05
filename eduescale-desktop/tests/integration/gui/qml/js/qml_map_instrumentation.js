Object.defineProperty(window, "maplibregl", {
    configurable: true,
    set(library) {
        const Map = library.Map;
        library.Map = class extends Map {
            constructor(...args) {
                super(...args);
                window.map = this;
            }
        };
        Object.defineProperty(window, "maplibregl", {
            value: library, configurable: true, writable: true
        });
    }
});
Object.defineProperty(window, "QWebChannel", {
    configurable: false,
    get() { return this.testChannel; },
    set(Channel) {
        this.testChannel = function(transport, callback) {
            return new Channel(transport, channel => {
                window.bridge = channel.objects.mapBridge;
                callback(channel);
            });
        };
    }
});
function captureFactory(name, target) {
    let factory;
    Object.defineProperty(window, name, {
        configurable: true,
        get() { return factory; },
        set(value) {
            factory = (...args) => {
                const result = value(...args);
                window[target] = result;
                return result;
            };
        }
    });
}
captureFactory("createBoundaryController", "testBoundaries");
captureFactory("createSchoolLayer", "schoolLayer");
captureFactory("createTravelLayer", "travelLayer");
Object.defineProperty(window, "currentFeatures", {
    get() { return window.testBoundaries.features; }
});
for (const name of ["featureCode", "polygons", "insidePolygon", "interiorPoint"])
    window[name] = (...args) => window.testBoundaries[name](...args);
