window.createBoundaryController = function(getMap, getBridge, getTravel, reportError) {
    let hierarchy = null;
    let districtFeaturesPromise = null;
    let currentLevel = "department";
    let currentFeatures = [];
    let currentLoadedFeatures = [];
    let selectedCodes = new Set();
    let appliedSelectedCodes = new Set();
    let loadedFeatureCodes = new Set();
    let currentRequestId = 0;
    let currentSelectionCodes = [];
    let sourceLoadHandler = null;
    let districtBatchFrame = null;
    const districtBatchSize = 100;

    function cancelSourceLoading() {
        const map = getMap();
        if (map && sourceLoadHandler) {
            map.off("sourcedata", sourceLoadHandler);
            sourceLoadHandler = null;
        }
        if (districtBatchFrame !== null) {
            cancelAnimationFrame(districtBatchFrame);
            districtBatchFrame = null;
        }
    }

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
                        provinces.size === 0
                            || provinces.has(String(feature.properties.ubigeo).slice(0, 4))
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

    function polygonBounds(polygon) {
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
        for (const ring of polygon) {
            for (const point of ring) {
                minX = Math.min(minX, point[0]);
                minY = Math.min(minY, point[1]);
                maxX = Math.max(maxX, point[0]);
                maxY = Math.max(maxY, point[1]);
            }
        }
        return {minX, minY, maxX, maxY};
    }

    function boundsIntersect(left, right) {
        return left.minX <= right.maxX && left.maxX >= right.minX
            && left.minY <= right.maxY && left.maxY >= right.minY;
    }

    function pointOnSegment(point, start, end) {
        const cross = (end[0] - start[0]) * (point[1] - start[1])
            - (end[1] - start[1]) * (point[0] - start[0]);
        const epsilon = 1e-10;
        return Math.abs(cross) <= epsilon
            && point[0] >= Math.min(start[0], end[0]) - epsilon
            && point[0] <= Math.max(start[0], end[0]) + epsilon
            && point[1] >= Math.min(start[1], end[1]) - epsilon
            && point[1] <= Math.max(start[1], end[1]) + epsilon;
    }

    function segmentsIntersect(a, b, c, d) {
        const orientation = (first, second, point) =>
            (second[0] - first[0]) * (point[1] - first[1])
                - (second[1] - first[1]) * (point[0] - first[0]);
        const abC = orientation(a, b, c);
        const abD = orientation(a, b, d);
        const cdA = orientation(c, d, a);
        const cdB = orientation(c, d, b);
        if (((abC > 0 && abD < 0) || (abC < 0 && abD > 0))
                && ((cdA > 0 && cdB < 0) || (cdA < 0 && cdB > 0)))
            return true;
        return pointOnSegment(c, a, b) || pointOnSegment(d, a, b)
            || pointOnSegment(a, c, d) || pointOnSegment(b, c, d);
    }

    function ringsIntersect(left, right) {
        for (let leftIndex = 0; leftIndex < left.length; leftIndex++) {
            const leftStart = left[leftIndex];
            const leftEnd = left[(leftIndex + 1) % left.length];
            for (let rightIndex = 0; rightIndex < right.length; rightIndex++) {
                if (segmentsIntersect(
                    leftStart,
                    leftEnd,
                    right[rightIndex],
                    right[(rightIndex + 1) % right.length]
                ))
                    return true;
            }
        }
        return false;
    }

    function polygonIntersects(left, right) {
        if (left[0].some(point => insidePolygon(point, right))
                || right[0].some(point => insidePolygon(point, left)))
            return true;
        return left.some(leftRing => right.some(rightRing =>
            ringsIntersect(leftRing, rightRing)
        ));
    }

    function districtSuggestionsForAreas(areas) {
        if (!Array.isArray(areas) || areas.length === 0)
            return Promise.reject(new Error("No hay áreas de alcance para analizar."));

        const areaPolygons = [];
        function addGeometry(geometry) {
            const geometryPolygons = polygons(geometry);
            if (geometryPolygons.length === 0)
                throw new Error("El área de alcance no contiene polígonos válidos.");
            for (const polygon of geometryPolygons) {
                const bounds = polygonBounds(polygon);
                if (!Number.isFinite(bounds.minX) || !Number.isFinite(bounds.minY)
                        || !Number.isFinite(bounds.maxX) || !Number.isFinite(bounds.maxY))
                    throw new Error("El área de alcance contiene coordenadas inválidas.");
                areaPolygons.push({polygon, bounds});
            }
        }
        for (const area of areas) {
            if (area && area.type === "FeatureCollection"
                    && Array.isArray(area.features)) {
                for (const feature of area.features)
                    addGeometry(feature && feature.geometry);
            } else if (area && area.type === "Feature") {
                addGeometry(area.geometry);
            } else {
                addGeometry(area);
            }
        }
        if (areaPolygons.length === 0)
            return Promise.reject(new Error("El área de alcance no contiene polígonos válidos."));

        const provinceCodes = hierarchy.provinces.features.map(feature =>
            String(feature.properties.code)
        );
        return getVisibleFeatures("district", provinceCodes).then(features =>
            features.filter(feature =>
                polygons(feature.geometry).some(polygon => {
                    const bounds = polygonBounds(polygon);
                    return areaPolygons.some(area =>
                        boundsIntersect(bounds, area.bounds)
                            && polygonIntersects(polygon, area.polygon)
                    );
                })
            ).map(feature => {
                const point = interiorPoint(feature.geometry);
                if (!point)
                    throw new Error(
                        "No se pudo encontrar un punto representativo para el distrito "
                            + String(feature.properties.ubigeo) + "."
                    );
                return {
                    code: String(feature.properties.ubigeo),
                    latitude: point[1],
                    longitude: point[0]
                };
            }).sort((left, right) => left.code.localeCompare(right.code))
        );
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
        const availableCodes = new Set(currentFeatures.map(featureCode));
        const nextCodes = new Set(
            codes.map(String).filter(code => availableCodes.has(code))
        );
        const nextAppliedCodes = new Set(
            Array.from(nextCodes).filter(code => loadedFeatureCodes.has(code))
        );
        for (const code of appliedSelectedCodes) {
            if (!nextCodes.has(code))
                getMap().setFeatureState(
                    {source: "boundaries", id: code},
                    {selected: false}
                );
        }
        for (const code of nextAppliedCodes) {
            if (!appliedSelectedCodes.has(code))
                getMap().setFeatureState(
                    {source: "boundaries", id: code},
                    {selected: true}
                );
        }
        selectedCodes = nextCodes;
        appliedSelectedCodes = nextAppliedCodes;
    }

    function reportMapReady(requestId) {
        if (currentRequestId !== requestId)
            return;
        getBridge().reportMapReady(
            currentLevel,
            currentLoadedFeatures.length,
            requestId,
            getMap().getZoom(),
            JSON.stringify(getMap().getBounds().toArray()),
            getMap().getMinZoom()
        );
    }

    function loadDistrictFeaturesInBatches(features, requestId) {
        const map = getMap();
        const source = map.getSource("boundaries");
        let nextFeature = 0;
        let batch = [];
        let waitingForClear = true;
        let fitStarted = false;
        let readyReported = false;

        currentLoadedFeatures = [];
        appliedSelectedCodes = new Set();
        loadedFeatureCodes = new Set();

        const appendNextBatch = () => {
            if (currentRequestId !== requestId)
                return;
            batch = features.slice(nextFeature, nextFeature + districtBatchSize);
            nextFeature += batch.length;
            source.updateData({add: batch});
        };

        sourceLoadHandler = event => {
            if (event.sourceId !== "boundaries" || !event.isSourceLoaded
                    || currentRequestId !== requestId)
                return;

            if (waitingForClear) {
                waitingForClear = false;
                appendNextBatch();
                return;
            }

            currentLoadedFeatures.push(...batch);
            for (const feature of batch)
                loadedFeatureCodes.add(featureCode(feature));
            applySelection(currentSelectionCodes);

            if (!fitStarted) {
                fitStarted = true;
                getBridge().reportMapProgress(
                    currentLevel, currentLoadedFeatures.length, requestId
                );
                map.once("moveend", () => {
                    if (currentRequestId !== requestId)
                        return;
                    readyReported = true;
                    reportMapReady(requestId);
                });
                fitFeatures(features);
            } else if (!readyReported) {
                getBridge().reportMapProgress(
                    currentLevel, currentLoadedFeatures.length, requestId
                );
            } else if (readyReported) {
                reportMapReady(requestId);
            }

            if (nextFeature < features.length) {
                districtBatchFrame = requestAnimationFrame(() => {
                    districtBatchFrame = null;
                    appendNextBatch();
                });
            } else {
                map.off("sourcedata", sourceLoadHandler);
                sourceLoadHandler = null;
            }
        };
        map.on("sourcedata", sourceLoadHandler);
        source.setData({type: "FeatureCollection", features: []});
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
        cancelSourceLoading();
        currentLevel = String(level);
        currentSelectionCodes = codes.map(String);
        currentRequestId = Number(requestId);
        getVisibleFeatures(currentLevel, parentCodes)
            .then(features => {
                if (currentRequestId !== Number(requestId))
                    return;
                currentFeatures = features;
                selectedCodes = new Set();
                appliedSelectedCodes = new Set();
                const source = getMap().getSource("boundaries");
                if (!source)
                    return;
                if (currentLevel === "district" && features.length > districtBatchSize) {
                    loadDistrictFeaturesInBatches(features, currentRequestId);
                    return;
                }
                currentLoadedFeatures = features;
                loadedFeatureCodes = new Set(features.map(featureCode));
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
                        reportMapReady(currentRequestId);
                    });
                    fitFeatures(features);
                }
                sourceLoadHandler = onBoundarySourceLoaded;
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
        appliedSelectedCodes = new Set();
        const map = getMap();
        cancelSourceLoading();
        if (currentLevel === "district") {
            loadDistrictFeaturesInBatches(currentFeatures, currentRequestId);
            return;
        }
        const source = map.getSource("boundaries");
        currentLoadedFeatures = currentFeatures.slice();
        loadedFeatureCodes = new Set(currentLoadedFeatures.map(featureCode));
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
        insidePolygon, interiorPoint, districtSuggestionsForAreas,
        setSelectedCodes, setMapView,
        selectBoundary, restoreAfterStyle
    });
};
