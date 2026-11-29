function setTravelOrigin(coordinates, districtName) {
    const lookupId = ++travelOriginLookupId;
    if (!travelOriginMarker) {
        travelOriginMarker = new maplibregl.Marker({color: "#D14333", draggable: true})
            .setLngLat(coordinates).addTo(map);
        travelOriginMarker.on("dragend", () => {
            const position = travelOriginMarker.getLngLat();
            setTravelOrigin([position.lng, position.lat]);
        });
    } else {
        travelOriginMarker.setLngLat(coordinates);
    }
    bridge.setTravelOriginFromWeb(
        coordinates[1], coordinates[0], districtName || ""
    );
    if (!districtName) {
        findDistrictAtPoint(coordinates).then(feature => {
            if (lookupId !== travelOriginLookupId)
                return;
            bridge.setTravelOriginDistrictFromWeb(
                feature
                    ? districtTravelLabel(feature)
                    : "Distrito no identificado"
            );
        }).catch(error => {
            if (lookupId === travelOriginLookupId) {
                bridge.reportTravelError(
                    "No se pudo identificar el distrito: " + String(error)
                );
            }
        });
    }
}

function districtTravelLabel(feature) {
    const properties = feature.properties;
    return [
        properties.district,
        properties.province,
        properties.department
    ].filter(Boolean).join(" · ");
}

function findDistrictAtPoint(point) {
    if (!hierarchy || !hierarchy.provinces
            || !Array.isArray(hierarchy.provinces.features)) {
        return Promise.reject(
            new Error("No se cargaron los límites de provincias.")
        );
    }
    const province = hierarchy.provinces.features.find(feature =>
        polygons(feature.geometry).some(polygon => insidePolygon(point, polygon))
    );
    if (!province)
        return Promise.resolve(null);
    return getVisibleFeatures(
        "district", [String(province.properties.code)]
    ).then(features => features.find(feature =>
        polygons(feature.geometry).some(polygon => insidePolygon(point, polygon))
    ));
}

window.pickTravelOrigin = function(mode) {
    travelPickMode = mode;
    map.getCanvas().style.cursor = mode ? "crosshair" : "";
};

window.setTravelEnabled = function(enabled) {
    travelEnabled = Boolean(enabled);
    if (!travelEnabled) {
        window.pickTravelOrigin("");
        travelOriginLookupId++;
        if (travelOriginMarker) {
            travelOriginMarker.remove();
            travelOriginMarker = null;
        }
    }
};

function stopTravelRenderMeasurement() {
    if (!travelRenderMeasurement)
        return;
    map.off("sourcedata", travelRenderMeasurement.onSourceData);
    map.off("render", travelRenderMeasurement.onRender);
    clearTimeout(travelRenderMeasurement.timeout);
    travelRenderMeasurement = null;
}

window.setTravelArea = function(area, requestId, method) {
    const road = method === "road";
    const circle = method === "road-circle";
    const sourceId = circle ? "travel-road-circle" : road ? "travel-road-area" : "travel-area";
    if (requestId != null || !area)
        stopTravelRenderMeasurement();
    if (circle)
        travelRoadCircle = area;
    else if (road)
        travelRoadArea = area;
    else
        travelArea = area;
    const source = map && map.getSource(sourceId);
    if (!source) {
        if (area && bridge && requestId != null)
            bridge.reportTravelAreaRendered(requestId, 0, "Capa del mapa no disponible.");
        return;
    }
    if (!area) {
        source.setData({type: "FeatureCollection", features: []});
        return;
    }
    if (requestId == null) {
        source.setData(area);
        return;
    }
    const started = performance.now();
    const measurement = {
        onSourceData: null,
        onRender: null,
        timeout: null
    };
    const finish = error => {
        if (travelRenderMeasurement !== measurement)
            return;
        const seconds = (performance.now() - started) / 1000;
        stopTravelRenderMeasurement();
        if (bridge)
            bridge.reportTravelAreaRendered(requestId, seconds, error);
    };
    measurement.onRender = () => finish("");
    measurement.onSourceData = event => {
        if (event.sourceId !== sourceId || !event.isSourceLoaded)
            return;
        if (map.getSource(sourceId) !== source) {
            finish("La capa del mapa cambió durante el dibujo.");
            return;
        }
        map.off("sourcedata", measurement.onSourceData);
        map.once("render", measurement.onRender);
        map.triggerRepaint();
    };
    measurement.timeout = setTimeout(
        () => finish("El mapa no terminó de dibujar el área."),
        30000
    );
    travelRenderMeasurement = measurement;
    map.on("sourcedata", measurement.onSourceData);
    source.setData(area);
};

