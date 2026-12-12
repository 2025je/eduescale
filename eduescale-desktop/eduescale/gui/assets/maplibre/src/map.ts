(() => {
    let map: import("maplibre-gl").Map | null = null;
    let bridge: MapBridge | null = null;
    const offlineMode = new URLSearchParams(location.search).get("offline") === "1";
    let currentMapStyle = offlineMode ? "empty" : "osm";
    let mapStyleChangeId = 0;
    let lastCursorReport = 0;
    let pendingError = "";
    let popup: import("maplibre-gl").Popup | null = null;

    function reportError(error: unknown) {
        const message = error && typeof error === "object" && "message" in error
            ? String(error.message) : String(error);
        if (bridge)
            bridge.reportMapError(message);
        else
            pendingError = message;
    }

    window.addEventListener("error", event => reportError(event.message));
    window.addEventListener("unhandledrejection", event => reportError(event.reason));

    const boundaryController = window.createBoundaryController(
        () => map, () => bridge, () => travelLayer, reportError
    );
    const schoolLayer = window.createSchoolLayer(() => map, () => bridge);
    const travelLayer = window.createTravelLayer(() => map, () => bridge, boundaryController);
    Object.assign(window, {
        setSelectedCodes: boundaryController.setSelectedCodes,
        setMapView: boundaryController.setMapView,
        selectBoundary: boundaryController.selectBoundary,
        setOriginBoundary: boundaryController.setOriginBoundary,
        clearPlaceHighlight: boundaryController.clearPlaceHighlight,
        appendSchoolLocations: schoolLayer.appendSchoolLocations,
        removeSchoolLocations: schoolLayer.removeSchoolLocations,
        fitSchoolFeatures: schoolLayer.fitSchoolFeatures,
        focusSchool: schoolLayer.focusSchool,
        clearSchoolLocations: schoolLayer.clearSchoolLocations,
        setSchoolMode: schoolLayer.setSchoolMode,
        setSchoolOverlay: schoolLayer.setSchoolOverlay,
        setSchoolsVisible: schoolLayer.setSchoolsVisible,
        setSchoolClustering: schoolLayer.setSchoolClustering,
        setSchoolVisits: schoolLayer.setSchoolVisits,
        setRoute: travelLayer.setRoute,
        setLayerStyles: (styles: LayerStyles) => {
            storeLayerStyles(map, styles);
            travelLayer.refreshRadius(styles.reach.radiusKm);
        },
        applyLayerOps: (ops: LayerOp[]) => runLayerOps(map, ops),
        pickTravelOrigin: travelLayer.pickTravelOrigin,
        setTravelEnabled: travelLayer.setTravelEnabled,
        setTravelArea: travelLayer.setTravelArea,
        suggestDistrictsWithinTravelArea: travelLayer.suggestDistrictsWithinTravelArea,
        resizeMap() { if (map) map.resize(); }
    });
    window.restoreMapCamera = function(camera) {
        if (map)
            map.jumpTo({center: [camera.longitude, camera.latitude], zoom: camera.zoom});
    };
    window.zoomMapBy = function(delta) {
        if (map)
            map.easeTo({zoom: map.getZoom() + delta, duration: 200});
    };
    window.setMapBearing = function(bearing) {
        if (map)
            map.setBearing(bearing);
    };
    window.rotateMapBy = function(delta) {
        if (map)
            map.easeTo({bearing: map.getBearing() + delta, duration: 200});
    };
    window.resetMapBearing = function() {
        if (map)
            map.easeTo({bearing: 0, pitch: 0, duration: 300});
    };

    const measure = {active: false, points: [] as [number, number][]};

    function haversine(a: [number, number], b: [number, number]): number {
        const rad = Math.PI / 180;
        const dLat = (b[1] - a[1]) * rad;
        const dLng = (b[0] - a[0]) * rad;
        const h = Math.sin(dLat / 2) ** 2
            + Math.cos(a[1] * rad) * Math.cos(b[1] * rad) * Math.sin(dLng / 2) ** 2;
        return 2 * 6371008.8 * Math.asin(Math.min(1, Math.sqrt(h)));
    }

    function refreshMeasure() {
        const source = map && map.getSource<import("maplibre-gl").GeoJSONSource>("measure");
        let total = 0;
        for (let i = 1; i < measure.points.length; i++)
            total += haversine(measure.points[i - 1], measure.points[i]);
        if (source) {
            const features: import("geojson").Feature[] = measure.points.map(point => ({
                type: "Feature", properties: {},
                geometry: {type: "Point", coordinates: point}
            }));
            if (measure.points.length > 1)
                features.push({
                    type: "Feature", properties: {},
                    geometry: {type: "LineString", coordinates: measure.points}
                });
            source.setData({type: "FeatureCollection", features});
        }
        if (bridge)
            bridge.reportMeasure(total, measure.points.length);
    }

    window.setMeasureMode = function(active) {
        measure.active = Boolean(active);
        if (map)
            map.getCanvas().style.cursor = measure.active ? "crosshair" : "";
    };
    window.clearMeasure = function() {
        measure.points = [];
        refreshMeasure();
    };
    window.addMeasurePoint = function(longitude, latitude) {
        measure.points.push([longitude, latitude]);
        refreshMeasure();
    };
    window.centerMapAt = function(longitude, latitude) {
        if (map)
            map.easeTo({center: [longitude, latitude], duration: 400});
    };
    window.setTravelOriginAt = function(longitude, latitude) {
        if (map)
            travelLayer.setOrigin([longitude, latitude]);
    };
    window.undoMeasurePoint = function() {
        measure.points.pop();
        refreshMeasure();
    };

    const COORDINATES = /^\s*(-?\d+(?:[.,]\d+)?)\s*[,; ]\s*(-?\d+(?:[.,]\d+)?)\s*$/;

    function parseCoordinates(query: string): [number, number] | null {
        const match = COORDINATES.exec(query);
        if (!match)
            return null;
        const lat = Number(match[1].replace(",", "."));
        const lng = Number(match[2].replace(",", "."));
        return Math.abs(lat) <= 90 && Math.abs(lng) <= 180 ? [lng, lat] : null;
    }

    function normalizeText(text: string): string {
        return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    }

    function searchEverything(query: string): PlaceSearchResult[] {
        const results: PlaceSearchResult[] = [];
        const point = parseCoordinates(query);
        if (point)
            results.push({
                level: "point",
                code: point.join(","),
                label: `${point[1].toFixed(5)}, ${point[0].toFixed(5)}`,
                subtitle: "Coordenadas"
            });
        results.push(...boundaryController.searchPlaces(query));
        const needle = normalizeText(query.trim());
        if (needle.length >= 3) {
            let found = 0;
            for (const feature of schoolLayer.features) {
                const name = String(feature.properties.nombre ?? "");
                if (!normalizeText(name).includes(needle))
                    continue;
                results.push({
                    level: "school",
                    code: String(feature.properties.schoolId),
                    label: name,
                    subtitle: "Colegio"
                });
                if (++found >= 5)
                    break;
            }
        }
        return results;
    }

    window.searchPlaces = (query: string) => JSON.stringify(searchEverything(query));
    window.searchCandidates = () => JSON.stringify(boundaryController.searchCandidates());
    window.focusPlace = function(level, code) {
        if (!map)
            return false;
        if (level === "point") {
            const [lng, lat] = code.split(",").map(Number);
            map.easeTo({center: [lng, lat], zoom: Math.max(map.getZoom(), 14), duration: 500});
            return true;
        }
        if (level === "school") {
            const feature = schoolLayer.features.find(item => item.properties.schoolId === code);
            if (!feature)
                return false;
            schoolLayer.focusSchool(
                feature.geometry.coordinates[0], feature.geometry.coordinates[1]
            );
            if (bridge)
                bridge.selectSchoolFromWeb(code);
            return true;
        }
        return boundaryController.focusPlace(level, code);
    };

    function areaAt(point: import("maplibre-gl").PointLike): string {
        if (schoolLayer.mode || !map.getLayer("boundary-fill"))
            return "";
        const properties = map.queryRenderedFeatures(point, {
            layers: ["boundary-fill"]
        })[0]?.properties;
        if (!properties)
            return "";
        return boundaryController.level === "department"
            ? properties.name
            : boundaryController.level === "province"
            ? properties.name + " · " + properties.department
            : properties.district + " · " + properties.province;
    }

    function schoolAt(point: {x: number; y: number}, tolerance: number) {
        if (!(schoolLayer.mode || schoolLayer.overlay) || !schoolLayer.visible
                || !map.getLayer("school-points"))
            return null;
        return map.queryRenderedFeatures([
            [point.x - tolerance, point.y - tolerance],
            [point.x + tolerance, point.y + tolerance]
        ], {layers: ["school-points"]})[0]?.properties ?? null;
    }

    function applyMapStyle(styleKey: string, force: boolean) {
        const styleConfig = MAP_STYLES[styleKey];
        if (!styleConfig) {
            reportError(new Error("El estilo de mapa seleccionado no es válido."));
            return;
        }
        if (offlineMode && styleConfig.type !== "empty" && styleConfig.type !== "protomaps") {
            reportError(new Error("Los estilos en línea no están disponibles en modo offline."));
            return;
        }
        if (!map || (!force && styleKey === currentMapStyle))
            return;

        currentMapStyle = styleKey;
        const changeId = ++mapStyleChangeId;
        map.once("style.load", () => {
            if (changeId !== mapStyleChangeId)
                return;
            addBoundaryLayers(map, boundaryController, schoolLayer, travelLayer);
            boundaryController.restoreAfterStyle(() => changeId === mapStyleChangeId);
            const schoolsSource = map.getSource<
                import("maplibre-gl").GeoJSONSource
            >("schools-live");
            const schoolFeatures = schoolLayer.features;
            if (schoolFeatures.length)
                schoolsSource.updateData({add: schoolFeatures});
            schoolLayer.setSchoolMode(schoolLayer.mode);
            refreshMeasure();
        });
        map.setStyle(mapStyleDefinition(styleConfig));
    }

    window.setMapStyle = function(styleName) {
        applyMapStyle(String(styleName), false);
    };

    const pmtilesProtocol = new pmtiles.Protocol();
    maplibregl.addProtocol("pmtiles", pmtilesProtocol.tile);

    class BasemapSource {
        readonly url: string;
        constructor(url: string) { this.url = url; }
        getKey() { return this.url; }
        async getBytes(offset: number, length: number, signal?: AbortSignal) {
            const response = await fetch(
                `${this.url}?offset=${offset}&length=${length}`, {signal}
            );
            if (!response.ok)
                throw new Error("No se pudo leer el mapa offline.");
            return {data: await response.arrayBuffer()};
        }
    }

    class BufferSource {
        readonly key: string;
        readonly buffer: ArrayBuffer;
        constructor(key: string, buffer: ArrayBuffer) {
            this.key = key;
            this.buffer = buffer;
        }
        getKey() { return this.key; }
        async getBytes(offset: number, length: number) {
            return {data: this.buffer.slice(offset, offset + length)};
        }
    }

    window.setOfflineMapBase = function(baseUrl) {
        setOfflineMapBaseUrl(baseUrl);
        if (offlineMapBase)
            pmtilesProtocol.add(
                new pmtiles.PMTiles(new BasemapSource(offlineMapBase + "/peru.pmtiles"))
            );
        if (MAP_STYLES[currentMapStyle].type === "protomaps")
            applyMapStyle(currentMapStyle, true);
    };

    function reportSchoolViewport() {
        if (!map || !bridge)
            return;
        const bounds = map.getBounds();
        bridge.reportSchoolViewport(
            bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()
        );
    }

    function createMap() {
        map = new maplibregl.Map({
            container: "map",
            center: [-75, -9],
            zoom: 3,
            minZoom: 1,
            maxZoom: 19,
            dragRotate: true,
            pitchWithRotate: false,
            attributionControl: false,
            style: mapStyleDefinition(MAP_STYLES[currentMapStyle])
        });
        map.addControl(
            new maplibregl.AttributionControl({compact: false}),
            "bottom-right"
        );
        // El zoom, el giro y la brújula son widgets de QML (MapNavigationControls).
        map.addControl(
            new maplibregl.ScaleControl({unit: "metric", maxWidth: 110}), "bottom-left"
        );
        popup = new maplibregl.Popup({
            closeButton: false,
            closeOnClick: false,
            offset: 8
        });

        map.on("load", () => {
            addBoundaryLayers(map, boundaryController, schoolLayer, travelLayer);
            bridge.initializeMapView();
            bridge.reportZoom(map.getZoom());
            bridge.reportBearing(map.getBearing());
            reportSchoolViewport();
        });
        map.on("rotate", () => {
            if (bridge)
                bridge.reportBearing(map.getBearing());
        });
        map.on("zoom", () => {
            if (bridge)
                bridge.reportZoom(map.getZoom());
        });
        map.on("moveend", () => {
            if (bridge) {
                const center = map.getCenter();
                bridge.reportCamera(center.lng, center.lat, map.getZoom());
                reportSchoolViewport();
            }
        });

        map.on("click", event => {
            if (measure.active) {
                measure.points.push([event.lngLat.lng, event.lngLat.lat]);
                refreshMeasure();
                return;
            }
            if (travelLayer.pickMode) {
                travelLayer.pickTravelOrigin("");
                const point = [event.lngLat.lng, event.lngLat.lat];
                travelLayer.findDistrictAtPoint(point).then(district => {
                    if (!district) {
                        bridge.reportTravelError("No se encontró un distrito en ese punto.");
                        return;
                    }
                    return travelLayer.setDistrictOrigin(
                        district, boundaryController.interiorPoint(district.geometry)
                    );
                }).catch(error => bridge.reportTravelError(String(error)));
                return;
            }
            if ((schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible && schoolLayer.ready) {
                const clusters = map.queryRenderedFeatures(event.point, {
                    layers: ["school-clusters", "school-cluster-count"]
                });
                if (clusters.length && clusters[0].geometry.type === "Point") {
                    map.easeTo({
                        center: [
                            clusters[0].geometry.coordinates[0],
                            clusters[0].geometry.coordinates[1]
                        ],
                        zoom: Math.min(map.getZoom() + 2, map.getMaxZoom()),
                        duration: 250
                    });
                    return;
                }

                const hitTolerance = 8;
                const nearbyPoints = map.queryRenderedFeatures([
                    [event.point.x - hitTolerance, event.point.y - hitTolerance],
                    [event.point.x + hitTolerance, event.point.y + hitTolerance]
                ], {layers: ["school-points"]});
                let nearestSchool = null;
                let nearestDistance = Infinity;
                for (const feature of nearbyPoints) {
                    if (feature.geometry.type !== "Point")
                        continue;
                    const screenPoint = map.project([
                        feature.geometry.coordinates[0],
                        feature.geometry.coordinates[1]
                    ]);
                    const distance = Math.hypot(
                        screenPoint.x - event.point.x,
                        screenPoint.y - event.point.y
                    );
                    if (distance < nearestDistance) {
                        nearestSchool = feature;
                        nearestDistance = distance;
                    }
                }
                if (bridge && nearestSchool && nearestSchool.properties) {
                    bridge.selectSchoolFromWeb(
                        String(nearestSchool.properties.schoolId)
                    );
                    return;
                }
            }
            if (!schoolLayer.mode) {
                const boundaries = map.queryRenderedFeatures(event.point, {
                    layers: ["boundary-fill"]
                });
                if (boundaries.length) {
                    const code = String(boundaries[0].properties?.mapId);
                    const original = event.originalEvent;
                    // Ctrl/Mayús/Alt + clic fija el origen; el clic simple solo selecciona.
                    if (original.ctrlKey || original.metaKey || original.shiftKey || original.altKey)
                        boundaryController.setOriginBoundary(code);
                    else
                        boundaryController.selectBoundary(code);
                }
            }
        });

        map.on("mousemove", event => {
            const now = performance.now();
            if (!bridge || now - lastCursorReport < 50)
                return;
            lastCursorReport = now;
            const hit = schoolAt(event.point, 6);
            bridge.reportCursor(
                event.lngLat.lng, event.lngLat.lat, areaAt(event.point),
                hit ? String(hit.nombre ?? "") : ""
            );
        });
        let rightDown: {x: number; y: number} | null = null;
        map.getCanvas().addEventListener("mousedown", event => {
            rightDown = event.button === 2 ? {x: event.clientX, y: event.clientY} : null;
        });
        map.on("contextmenu", event => {
            // Girar con el botón derecho también emite contextmenu; se ignora si hubo arrastre.
            if (!bridge || (rightDown
                    && Math.hypot(event.originalEvent.clientX - rightDown.x,
                        event.originalEvent.clientY - rightDown.y) > 4))
                return;
            const hit = schoolAt(event.point, 8);
            bridge.reportContextMenu(
                event.lngLat.lng, event.lngLat.lat, event.point.x, event.point.y,
                areaAt(event.point),
                hit ? String(hit.schoolId ?? "") : "", hit ? String(hit.nombre ?? "") : ""
            );
        });
        map.getCanvas().addEventListener("mouseleave", () => {
            if (bridge)
                bridge.clearCursor();
        });

        map.on("mouseenter", "school-clusters", () => {
            if ((schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible)
                map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "school-clusters", () => {
            if ((schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible)
                map.getCanvas().style.cursor = "";
        });

        map.on("mouseenter", "school-points", () => {
            if ((schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible)
                map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "school-points", () => {
            if ((schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible)
                map.getCanvas().style.cursor = "";
        });

        map.on("mousemove", "boundary-fill", event => {
            if (schoolLayer.mode)
                return;
            const feature = event.features && event.features[0];
            if (!feature || !feature.properties)
                return;
            map.getCanvas().style.cursor = "pointer";
            const properties = feature.properties;
            const label = document.createElement("span");
            label.textContent = boundaryController.level === "department"
                ? properties.name
                : boundaryController.level === "province"
                ? properties.name + " · " + properties.department
                : properties.district + " · " + properties.province;
            popup.setLngLat(event.lngLat).setDOMContent(label).addTo(map);
        });

        map.on("mouseleave", "boundary-fill", () => {
            if (!schoolLayer.mode)
                map.getCanvas().style.cursor = "";
            popup.remove();
        });
    }

    new QWebChannel(qt.webChannelTransport, channel => {
        bridge = channel.objects.mapBridge;
        if (pendingError) {
            reportError(pendingError);
            return;
        }
        Promise.all([
            fetch("../boundaries_index.json").then(response => {
                if (!response.ok)
                    throw new Error("No se pudo leer el índice geográfico local.");
                return response.json();
            }),
            fetch("../limites.pmtiles").then(response => {
                if (!response.ok)
                    throw new Error("No se pudo leer las teselas de límites.");
                return response.arrayBuffer();
            })
        ])
            .then(([index, tiles]) => {
                if (index.metadata.department_count !== 25
                        || index.metadata.province_count !== 196
                        || index.metadata.district_count !== 1892
                        || index.departments.features.length !== 25
                        || index.provinces.features.length !== 196
                        || index.districts.features.length !== 1892) {
                    throw new Error(
                        "La capa geográfica jerárquica está incompleta."
                    );
                }
                pmtilesProtocol.add(new pmtiles.PMTiles(new BufferSource("limites", tiles)));
                boundaryController.setHierarchy(index);
                createMap();
            })
            .catch(reportError);
    });
})();
