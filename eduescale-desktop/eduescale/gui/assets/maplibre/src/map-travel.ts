window.createTravelLayer = function(
    getMap,
    getBridge,
    boundaries
): TravelLayer {
    const travelState = {
        travelArea: null as import("geojson").GeoJSON | null,
        travelRoadArea: null as import("geojson").GeoJSON | null,
        travelRoadCircle: null as import("geojson").GeoJSON | null,
        travelRoadRadius: null as import("geojson").GeoJSON | null,
        travelRenderMeasurement: null as TravelRenderMeasurement | null,
        travelOriginMarker: null as import("maplibre-gl").Marker | null,
        travelOriginLookupId: 0,
        travelPickMode: "",
        travelEnabled: false
    };

    function setTravelOrigin(
        coordinates: MapCoordinate,
        districtName = ""
    ) {
        const lookupId = ++travelState.travelOriginLookupId;
        clearTravelAreas();
        if (!travelState.travelOriginMarker) {
            travelState.travelOriginMarker = new maplibregl.Marker({color: "#D14333", draggable: true})
                .setLngLat(coordinates).addTo(getMap());
            travelState.travelOriginMarker.on("dragend", () => {
                const position = travelState.travelOriginMarker.getLngLat();
                setTravelOrigin([position.lng, position.lat]);
            });
        } else {
            travelState.travelOriginMarker.setLngLat(coordinates);
        }
        getBridge().setTravelOriginFromWeb(
            coordinates[1], coordinates[0], districtName || "", lookupId
        );
        if (!districtName) {
            findDistrictAtPoint(coordinates).then(feature => {
                if (lookupId !== travelState.travelOriginLookupId)
                    return;
                getBridge().setTravelOriginDistrictFromWeb(
                    feature
                        ? districtTravelLabel(feature)
                        : "Distrito no identificado"
                );
            }).catch(error => {
                if (lookupId === travelState.travelOriginLookupId) {
                    getBridge().reportTravelError(
                        "No se pudo identificar el distrito: " + String(error)
                    );
                }
            });
        }
    }

    function districtTravelLabel(feature: MapFeature): string {
        const properties = feature.properties;
        return [
            properties.district,
            properties.province,
            properties.department
        ].filter(Boolean).join(" · ");
    }

    function findDistrictAtPoint(point: number[]): Promise<MapFeature | null | undefined> {
        if (!boundaries.provinces
                || !Array.isArray(boundaries.provinces.features)) {
            return Promise.reject(
                new Error("No se cargaron los límites de provincias.")
            );
        }
        const province = boundaries.provinces.features.find(feature =>
            boundaries.polygons(feature.geometry).some(polygon => boundaries.insidePolygon(point, polygon))
        );
        if (!province)
            return Promise.resolve(null);
        return boundaries.getVisibleFeatures(
            "district", [String(province.properties.code)]
        ).then(features => features.find(feature =>
            boundaries.polygons(feature.geometry).some(polygon => boundaries.insidePolygon(point, polygon))
        ));
    }

    function pickTravelOrigin(mode: string) {
        travelState.travelPickMode = mode;
        getMap().getCanvas().style.cursor = mode ? "crosshair" : "";
    };

    function setTravelEnabled(enabled: boolean) {
        travelState.travelEnabled = Boolean(enabled);
        if (!travelState.travelEnabled) {
            pickTravelOrigin("");
            travelState.travelOriginLookupId++;
            clearTravelAreas();
            if (travelState.travelOriginMarker) {
                travelState.travelOriginMarker.remove();
                travelState.travelOriginMarker = null;
            }
        }
    };

    function stopTravelRenderMeasurement() {
        if (!travelState.travelRenderMeasurement)
            return;
        getMap().off("sourcedata", travelState.travelRenderMeasurement.onSourceData);
        getMap().off("render", travelState.travelRenderMeasurement.onRender);
        clearTimeout(travelState.travelRenderMeasurement.timeout);
        travelState.travelRenderMeasurement = null;
    }

    function setTravelArea(
        area: import("geojson").GeoJSON | null,
        requestId?: number | null,
        method = "",
        originRevision?: number
    ) {
        if (originRevision !== undefined
                && originRevision !== travelState.travelOriginLookupId)
            return;
        const road = method === "road";
        const circle = method === "road-circle";
        const radius = method === "road-radius";
        const sourceId = radius ? "travel-road-radius" : circle ? "travel-road-circle"
            : road ? "travel-road-area" : "travel-area";
        if (requestId != null || !area)
            stopTravelRenderMeasurement();
        if (radius)
            travelState.travelRoadRadius = area;
        else if (circle)
            travelState.travelRoadCircle = area;
        else if (road)
            travelState.travelRoadArea = area;
        else
            travelState.travelArea = area;
        const source = getMap()
            && getMap().getSource<import("maplibre-gl").GeoJSONSource>(sourceId);
        if (!source) {
            if (area && getBridge() && requestId != null)
                getBridge().reportTravelAreaRendered(requestId, 0, "Capa del mapa no disponible.");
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
        const measurement: TravelRenderMeasurement = {
            onSourceData: () => {},
            onRender: () => {},
            timeout: 0
        };
        const finish = (error: string) => {
            if (travelState.travelRenderMeasurement !== measurement)
                return;
            const seconds = (performance.now() - started) / 1000;
            stopTravelRenderMeasurement();
            if (getBridge())
                getBridge().reportTravelAreaRendered(requestId, seconds, error);
        };
        measurement.onRender = () => finish("");
        measurement.onSourceData = event => {
            if (event.sourceId !== sourceId || !event.isSourceLoaded)
                return;
            if (getMap().getSource(sourceId) !== source) {
                finish("La capa del mapa cambió durante el dibujo.");
                return;
            }
            getMap().off("sourcedata", measurement.onSourceData);
            getMap().once("render", measurement.onRender);
            getMap().triggerRepaint();
        };
        measurement.timeout = setTimeout(
            () => finish("El mapa no terminó de dibujar el área."),
            30000
        );
        travelState.travelRenderMeasurement = measurement;
        getMap().on("sourcedata", measurement.onSourceData);
        source.setData(area);
    };

    function clearTravelAreas() {
        setTravelArea(null);
        setTravelArea(null, null, "road");
        setTravelArea(null, null, "road-circle");
        setTravelArea(null, null, "road-radius");
    }

    function suggestDistrictsWithinTravelArea(
        includeStraight: boolean,
        includeRoad: boolean
    ): Promise<void> {
        const areas: import("geojson").GeoJSON[] = [];
        if (includeStraight && travelState.travelArea)
            areas.push(travelState.travelArea);
        if (includeRoad && travelState.travelRoadArea)
            areas.push(travelState.travelRoadArea);
        if (areas.length === 0)
            return Promise.reject(new Error("No hay polígonos de alcance disponibles."));
        return Promise.resolve()
            .then(() => boundaries.districtSuggestionsForAreas(areas))
            .then(suggestions => {
                const bridge = getBridge();
                if (bridge)
                    bridge.reportTravelDistrictSuggestionsFromWeb(
                        JSON.stringify(suggestions)
                    );
            }).catch(error => {
                const bridge = getBridge();
                if (bridge)
                    bridge.reportTravelError(
                        "No se pudieron identificar los distritos del área: "
                            + String(error && error.message ? error.message : error)
                    );
            });
    }


    return Object.freeze({
        get enabled() { return travelState.travelEnabled; },
        get pickMode() { return travelState.travelPickMode; },
        get area() { return travelState.travelArea; },
        get roadArea() { return travelState.travelRoadArea; },
        get roadCircle() { return travelState.travelRoadCircle; },
        get roadRadius() { return travelState.travelRoadRadius; },
        get origin() {
            return travelState.travelOriginMarker
                ? travelState.travelOriginMarker.getLngLat() : null;
        },
        setOrigin: setTravelOrigin,
        findDistrictAtPoint,
        districtLabel: districtTravelLabel,
        pickTravelOrigin, setTravelEnabled, setTravelArea,
        suggestDistrictsWithinTravelArea
    });
};
