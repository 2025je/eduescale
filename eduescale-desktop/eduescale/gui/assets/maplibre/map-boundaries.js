window.createBoundaryController = function(getMap, getBridge, getTravel, reportError) {
    let hierarchy = null;
    let districtFeaturesPromise = null;
    let currentLevel = "department";
    let currentFeatures = [];
    let selectedCodes = new Set();
    let currentRequestId = 0;
    let currentSelectionCodes = [];

    function featureCode(feature) {
        return String(feature.properties.mapId);
    }

    function normalizeFeatures(features, level) {
        return features.map(feature => {
            const properties = {...feature.properties};
            const code = level === "district"
                ? properties.ubigeo : properties.code;
            if (level === "district")
                properties.provinceCode = String(code).slice(0, 4);
            properties.mapId = String(code);
            properties.mapLevel = level;
            properties.mapLabel = level === "district"
                ? properties.district : properties.name;
            return {...feature, properties};
        });
    }

    function getVisibleFeatures(level, parentCodes) {
        if (level === "department")
            return Promise.resolve(
                normalizeFeatures(hierarchy.departments.features, level)
            );

        if (level === "province") {
            const departments = new Set(parentCodes.map(String));
            return Promise.resolve(
                normalizeFeatures(
                    hierarchy.provinces.features.filter(feature =>
                        departments.has(String(feature.properties.departmentCode))
                    ),
                    level
                )
            );
        }

        if (level === "district") {
            const provinces = new Set(parentCodes.map(String));
            if (!districtFeaturesPromise) {
                districtFeaturesPromise = fetch("../districts_map.json")
                    .then(response => {
                        if (!response.ok)
                            throw new Error(
                                "No se pudo leer la capa geográfica de distritos."
                            );
                        return response.json();
                    })
                    .then(data => {
                        if (data.type !== "FeatureCollection"
                                || !Array.isArray(data.features)
                                || data.features.length !== 1892) {
                            throw new Error(
                                "La capa geográfica de distritos está incompleta."
                            );
                        }
                        return data.features;
                    })
                    .catch(error => {
                        districtFeaturesPromise = null;
                        throw error;
                    });
            }
            return districtFeaturesPromise.then(features =>
                normalizeFeatures(
                    features.filter(feature =>
                        provinces.has(String(feature.properties.ubigeo).slice(0, 4))
                    ),
                    level
                )
            );
        }
        return Promise.reject(new Error("Nivel geográfico desconocido."));
    }

    function fitFeatures(features) {
        const bounds = new maplibregl.LngLatBounds();
        function extendCoordinates(coordinates) {
            if (typeof coordinates[0] === "number") {
                bounds.extend(coordinates);
                return;
            }
            for (const child of coordinates)
                extendCoordinates(child);
        }
        for (const feature of features)
            extendCoordinates(feature.geometry.coordinates);
        if (bounds.isEmpty())
            throw new Error("No hay geometrías para mostrar en este nivel.");
        getMap().resize();
        const padding = currentLevel === "department" ? 40 : 24;
        const camera = getMap().cameraForBounds(bounds, {padding});
        if (currentLevel === "department")
            camera.zoom = Math.min(camera.zoom, 4);
        getMap().easeTo({...camera, duration: 250});
    }

    function insideRing(point, ring) {
        let inside = false;
        for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
            const a = ring[i], b = ring[j];
            if ((a[1] > point[1]) !== (b[1] > point[1])
                    && point[0] < (b[0] - a[0]) * (point[1] - a[1])
                        / (b[1] - a[1]) + a[0])
                inside = !inside;
        }
        return inside;
    }

    function polygons(geometry) {
        if (geometry.type === "Polygon")
            return [geometry.coordinates];
        if (geometry.type === "MultiPolygon")
            return geometry.coordinates;
        return [];
    }

    function insidePolygon(point, polygon) {
        return insideRing(point, polygon[0])
            && !polygon.slice(1).some(ring => insideRing(point, ring));
    }

    function interiorPoint(geometry) {
        let best = null, widest = 0;
        for (const polygon of polygons(geometry)) {
            let minY = Infinity, maxY = -Infinity;
            for (const point of polygon[0]) {
                minY = Math.min(minY, point[1]);
                maxY = Math.max(maxY, point[1]);
            }
            for (let step = 1; step <= 9; step++) {
                const y = minY + (maxY - minY) * step / 10;
                const crossings = [];
                for (const ring of polygon) {
                    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
                        const a = ring[i], b = ring[j];
                        if ((a[1] > y) !== (b[1] > y))
                            crossings.push(a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]));
                    }
                }
                crossings.sort((a, b) => a - b);
                for (let i = 0; i + 1 < crossings.length; i += 2) {
                    const width = crossings[i + 1] - crossings[i];
                    if (width > widest) {
                        widest = width;
                        best = [(crossings[i] + crossings[i + 1]) / 2, y];
                    }
                }
            }
        }
        return best;
    }

    function applySelection(codes) {
        const visibleCodes = new Set(currentFeatures.map(featureCode));
        const nextCodes = new Set(
            codes.map(String).filter(code => visibleCodes.has(code))
        );
        for (const code of selectedCodes) {
            if (!nextCodes.has(code))
                getMap().setFeatureState(
                    {source: "boundaries", id: code},
                    {selected: false}
                );
        }
        for (const code of nextCodes) {
            if (!selectedCodes.has(code))
                getMap().setFeatureState(
                    {source: "boundaries", id: code},
                    {selected: true}
                );
        }
        selectedCodes = nextCodes;
    }

    function setSelectedCodes(codes) {
        if (!getMap() || !Array.isArray(codes))
            return;
        currentSelectionCodes = codes.map(String);
        if (!getMap().getSource("boundaries")) {
            selectedCodes = new Set(currentSelectionCodes);
            return;
        }
        applySelection(currentSelectionCodes);
    }

    function setMapView(level, parentCodes, codes, requestId) {
        if (!getMap())
            return;
        currentLevel = String(level);
        currentSelectionCodes = codes.map(String);
        currentRequestId = Number(requestId);
        getVisibleFeatures(currentLevel, parentCodes)
            .then(features => {
                if (currentRequestId !== Number(requestId))
                    return;
                currentFeatures = features;
                selectedCodes = new Set();
                const source = getMap().getSource("boundaries");
                if (!source)
                    return;
                const onBoundarySourceLoaded = event => {
                    if (event.sourceId !== "boundaries" || !event.isSourceLoaded)
                        return;
                    getMap().off("sourcedata", onBoundarySourceLoaded);
                    if (currentRequestId !== Number(requestId))
                        return;
                    applySelection(currentSelectionCodes);
                    getMap().once("moveend", () => {
                        if (currentRequestId !== Number(requestId))
                            return;
                        getBridge().reportMapReady(
                            currentLevel,
                            features.length,
                            currentRequestId,
                            getMap().getZoom(),
                            JSON.stringify(getMap().getBounds().toArray()),
                            getMap().getMinZoom()
                        );
                    });
                    fitFeatures(features);
                }
                getMap().on("sourcedata", onBoundarySourceLoaded);
                source.setData({
                    type: "FeatureCollection",
                    features
                });
            })
            .catch(reportError);
    }

    function selectBoundary(code) {
        if (!getMap() || !getBridge())
            return;
        const normalizedCode = String(code);
        const feature = currentFeatures.find(
            item => featureCode(item) === normalizedCode
        );
        if (!feature)
            return;

        if (selectedCodes.has(normalizedCode))
            selectedCodes.delete(normalizedCode);
        else
            selectedCodes.add(normalizedCode);
        if (getTravel().enabled && currentLevel === "district"
                && selectedCodes.has(normalizedCode)) {
            const point = interiorPoint(feature.geometry);
            if (point)
                getTravel().setOrigin(point, getTravel().districtLabel(feature));
        }
        getMap().setFeatureState(
            {source: "boundaries", id: normalizedCode},
            {selected: selectedCodes.has(normalizedCode)}
        );
        getBridge().setSelectionFromWeb(
            currentLevel,
            JSON.stringify(Array.from(selectedCodes))
        );
    };


    function restoreAfterStyle(isCurrent) {
        selectedCodes = new Set();
        const map = getMap();
        const source = map.getSource("boundaries");
        const restoreSelection = event => {
            if (event.sourceId !== "boundaries" || !event.isSourceLoaded)
                return;
            map.off("sourcedata", restoreSelection);
            if (isCurrent())
                applySelection(currentSelectionCodes);
        };
        map.on("sourcedata", restoreSelection);
        source.setData({type: "FeatureCollection", features: currentFeatures});
    }

    return Object.freeze({
        setHierarchy(value) { hierarchy = value; },
        get level() { return currentLevel; },
        get features() { return currentFeatures.slice(); },
        get provinces() { return hierarchy && hierarchy.provinces; },
        departmentFeatures() { return normalizeFeatures(hierarchy.departments.features, "department"); },
        featureCode, normalizeFeatures, getVisibleFeatures, polygons,
        insidePolygon, interiorPoint, setSelectedCodes, setMapView,
        selectBoundary, restoreAfterStyle
    });
};
