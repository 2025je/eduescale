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
        route: null as import("geojson").GeoJSON | null,
        travelRenderMeasurement: null as TravelRenderMeasurement | null,
        travelOrigin: null as {lng: number; lat: number; label: string} | null,
        travelOriginLookupId: 0,
        radiusKm: 5,
        travelPickMode: "",
        travelEnabled: false
    };

    function originGeoJson(): import("geojson").FeatureCollection {
        const origin = travelState.travelOrigin;
        return {
            type: "FeatureCollection",
            features: origin ? [{
                type: "Feature",
                properties: {label: origin.label},
                geometry: {type: "Point", coordinates: [origin.lng, origin.lat]}
            }] : []
        };
    }

    function setOriginPoint(origin: {lng: number; lat: number; label: string} | null) {
        travelState.travelOrigin = origin;
        const source = getMap()
            && getMap().getSource<import("maplibre-gl").GeoJSONSource>("travel-origin");
        if (source)
            source.setData(originGeoJson());
    }

    const ORIGIN_KINDS = ["plaza", "locality", "center"];
    const ORIGIN_LABELS: Record<string, string> = {
        plaza: "Plaza de Armas", locality: "Localidad", center: "Centro del distrito"
    };
    const ORIGIN_CRITERIA: Record<string, string> = {
        plaza: "Plaza de Armas registrada en OpenStreetMap dentro del distrito.",
        locality: "El distrito no tiene una plaza registrada en OpenStreetMap; "
            + "se usó la localidad que lleva su nombre.",
        center: "El distrito no tiene plaza ni localidad registradas en OpenStreetMap; "
            + "se usó un punto interior del distrito."
    };

    function setTravelOrigin(
        coordinates: MapCoordinate,
        districtName = "",
        kind = ""
    ) {
        const lookupId = ++travelState.travelOriginLookupId;
        clearTravelAreas();
        setOriginPoint({
            lng: coordinates[0],
            lat: coordinates[1],
            label: districtName
                ? (ORIGIN_LABELS[kind] ?? "Plaza de Armas") + " · " + districtName.split(" · ")[0]
                : ""
        });
        getBridge().setTravelOriginFromWeb(
            coordinates[1], coordinates[0], districtName || "", lookupId
        );
        getBridge().setTravelOriginCriterionFromWeb(ORIGIN_CRITERIA[kind] ?? "");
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

    let plazasPromise: Promise<Record<string, number[]>> | null = null;

    function loadPlazas(): Promise<Record<string, number[]>> {
        if (!plazasPromise) {
            plazasPromise = fetch("../district_plazas.json")
                .then(response => {
                    if (!response.ok)
                        throw new Error("HTTP " + response.status);
                    return response.json();
                })
                .then(data => data.districts as Record<string, number[]>)
                .catch(() => {
                    plazasPromise = null;
                    return {};
                });
        }
        return plazasPromise;
    }

    // El origen de un distrito es su Plaza de Armas; si no hay dato, la localidad
    // homónima o un punto interior (`fallback`). El tercer valor guarda cuál fue.
    async function setDistrictOrigin(
        feature: MapFeature,
        fallback: number[] | null
    ): Promise<void> {
        const plazas = await loadPlazas();
        const code = String(feature.properties.ubigeo ?? feature.properties.mapId);
        const plaza = plazas[code];
        const point: MapCoordinate | null = plaza ? [plaza[0], plaza[1]] : (fallback as MapCoordinate | null);
        const kind = plaza ? ORIGIN_KINDS[plaza[2]] ?? "center" : "center";
        if (point)
            setTravelOrigin(point, districtTravelLabel(feature), kind);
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
            setOriginPoint(null);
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

    function radiusArea(radiusKm: number): import("geojson").GeoJSON | null {
        const origin = travelState.travelOrigin;
        if (!origin)
            return null;
        const latitude = origin.lat * Math.PI / 180;
        const longitude = origin.lng * Math.PI / 180;
        const angular = radiusKm / 6371.0088;
        const ring: number[][] = [];
        for (let index = 0; index < 128; index++) {
            const bearing = 2 * Math.PI * index / 128;
            const destLat = Math.asin(
                Math.sin(latitude) * Math.cos(angular)
                + Math.cos(latitude) * Math.sin(angular) * Math.cos(bearing)
            );
            const destLng = longitude + Math.atan2(
                Math.sin(bearing) * Math.sin(angular) * Math.cos(latitude),
                Math.cos(angular) - Math.sin(latitude) * Math.sin(destLat)
            );
            ring.push([destLng * 180 / Math.PI, destLat * 180 / Math.PI]);
        }
        ring.push(ring[0]);
        return {
            type: "Feature",
            properties: {},
            geometry: {type: "Polygon", coordinates: [ring]}
        };
    }

    function refreshRadius(radiusKm: number) {
        travelState.radiusKm = radiusKm;
        if (!travelState.travelRoadRadius)
            return;
        travelState.travelRoadRadius = radiusArea(radiusKm);
        const source = getMap()
            && getMap().getSource<import("maplibre-gl").GeoJSONSource>("travel-road-radius");
        if (source && travelState.travelRoadRadius)
            source.setData(travelState.travelRoadRadius);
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
        if (radius && area)
            area = radiusArea(travelState.radiusKm);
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

    function setRoute(route: import("geojson").GeoJSON | null) {
        travelState.route = route;
        const source = getMap()
            && getMap().getSource<import("maplibre-gl").GeoJSONSource>("school-route");
        if (source)
            source.setData(travelState.route || {type: "FeatureCollection", features: []});
    }

    function clearTravelAreas() {
        setTravelArea(null);
        setTravelArea(null, null, "road");
        setTravelArea(null, null, "road-circle");
        setTravelArea(null, null, "road-radius");
        setRoute(null);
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
        get route() { return travelState.route; },
        get origin() {
            return travelState.travelOrigin;
        },
        get originGeoJson() { return originGeoJson(); },
        setOrigin: setTravelOrigin,
        setDistrictOrigin,
        findDistrictAtPoint,
        districtLabel: districtTravelLabel,
        pickTravelOrigin, setTravelEnabled, setTravelArea, setRoute, refreshRadius,
        suggestDistrictsWithinTravelArea
    });
};
