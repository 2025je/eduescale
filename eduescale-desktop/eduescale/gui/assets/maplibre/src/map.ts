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
        searchPlaces: (query: string) =>
            JSON.stringify(boundaryController.searchPlaces(query)),
        focusPlace: boundaryController.focusPlace,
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
            let area = "";
            if (!schoolLayer.mode && map.getLayer("boundary-fill")) {
                const properties = map.queryRenderedFeatures(event.point, {
                    layers: ["boundary-fill"]
                })[0]?.properties;
                if (properties) {
                    area = boundaryController.level === "department"
                        ? properties.name
                        : boundaryController.level === "province"
                        ? properties.name + " · " + properties.department
                        : properties.district + " · " + properties.province;
                }
            }
            let school = "";
            if ((schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible
                    && map.getLayer("school-points")) {
                const tolerance = 6;
                const hit = map.queryRenderedFeatures([
                    [event.point.x - tolerance, event.point.y - tolerance],
                    [event.point.x + tolerance, event.point.y + tolerance]
                ], {layers: ["school-points"]})[0]?.properties;
                if (hit)
                    school = String(hit.nombre ?? "");
            }
            bridge.reportCursor(event.lngLat.lng, event.lngLat.lat, area, school);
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
