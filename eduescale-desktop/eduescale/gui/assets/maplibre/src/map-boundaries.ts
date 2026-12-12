window.createBoundaryController = function(
    getMap,
    getBridge,
    getTravel,
    reportError
): BoundaryController {
    const tileLayer = "boundaries";
    let hierarchy: MapHierarchy | null = null;
    let currentLevel = "department";
    let currentFeatures: MapFeature[] = [];
    let selectedCodes = new Set<string>();
    let appliedSelectedCodes = new Set<string>();
    let currentRequestId = 0;
    let currentSelectionCodes: string[] = [];
    let placeEntries: PlaceEntry[] | null = null;
    let placeHighlight: MapFeature | null = null;
    const emptyCollection: import("geojson").FeatureCollection = {
        type: "FeatureCollection",
        features: []
    };
    function visibleCodesFilter(features: MapFeature[]): MapFilter {
        return ["in", ["get", "mapId"], ["literal", features.map(featureCode)]];
    }

    function applyLevelFilter() {
        const map = getMap();
        if (!map || !map.getLayer("boundary-fill"))
            return;
        const visible = visibleCodesFilter(currentFeatures);
        map.setFilter("boundary-fill", visible);
        map.setFilter("boundary-selected-fill", visible);
        map.setFilter("boundary-selected-outline", visible);
        map.setFilter("boundary-outline", visible);
        map.setFilter("boundary-labels", [
            "all", visible, ["!=", ["get", "mapLevel"], "district"]
        ] as MapFilter);
        map.setFilter("boundary-district-labels", [
            "all", visible, ["==", ["get", "mapLevel"], "district"]
        ] as MapFilter);
    }

    function featureCode(feature: MapFeature): string {
        return String(feature.properties.mapId);
    }

    function normalizeFeatures(
        features: MapFeature[],
        level: string
    ): MapFeature[] {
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

    function getVisibleFeatures(
        level: string,
        parentCodes: string[]
    ): Promise<MapFeature[]> {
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
            return Promise.resolve(
                normalizeFeatures(
                    hierarchy.districts.features.filter(feature =>
                        provinces.size === 0
                            || provinces.has(String(feature.properties.ubigeo).slice(0, 4))
                    ),
                    level
                )
            );
        }
        return Promise.reject(new Error("Nivel geográfico desconocido."));
    }

    function boundsOf(features: MapFeature[]) {
        const bounds = new maplibregl.LngLatBounds();
        function extendCoordinates(coordinates: CoordinateTree) {
            if (typeof coordinates[0] === "number") {
                bounds.extend([coordinates[0], coordinates[1]] as MapCoordinate);
                return;
            }
            for (const child of coordinates) {
                if (Array.isArray(child))
                    extendCoordinates(child);
            }
        }
        for (const feature of features)
            extendCoordinates(feature.geometry.coordinates);
        return bounds;
    }

    function fitFeatures(features: MapFeature[]) {
        const bounds = boundsOf(features);
        if (bounds.isEmpty())
            throw new Error("No hay geometrías para mostrar en este nivel.");
        getMap().resize();
        const padding = currentLevel === "department" ? 40 : 24;
        const camera = getMap().cameraForBounds(bounds, {padding});
        if (currentLevel === "department")
            camera.zoom = Math.min(camera.zoom, 4);
        getMap().easeTo({...camera, duration: 250});
    }

    function searchText(value: unknown): string {
        return String(value || "").normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
    }

    function placeIndex(): PlaceEntry[] {
        if (placeEntries)
            return placeEntries;
        placeEntries = [
            ...hierarchy.departments.features.map(feature => ({
                level: "department" as const,
                code: String(feature.properties.code),
                label: String(feature.properties.name),
                subtitle: "Departamento",
            })),
            ...hierarchy.provinces.features.map(feature => ({
                level: "province" as const,
                code: String(feature.properties.code),
                label: String(feature.properties.name),
                subtitle: "Provincia · " + String(feature.properties.department),
            })),
            ...hierarchy.districts.features.map(feature => ({
                level: "district" as const,
                code: String(feature.properties.ubigeo),
                label: String(feature.properties.district),
                subtitle: "Distrito · " + feature.properties.province
                    + ", " + String(feature.properties.department),
            })),
        ].map(entry => ({...entry, key: searchText(entry.label)}));
        return placeEntries;
    }

    function searchPlaces(query: string, limit = 8): PlaceSearchResult[] {
        const needle = searchText(query);
        if (!hierarchy || !needle)
            return [];
        const levelOrder = {department: 0, province: 1, district: 2};
        return placeIndex()
            .filter(entry => entry.key.includes(needle))
            .map(entry => ({entry, rank: entry.key.startsWith(needle) ? 0 : 1}))
            .sort((left, right) =>
                left.rank - right.rank
                || levelOrder[left.entry.level] - levelOrder[right.entry.level]
                || left.entry.label.localeCompare(right.entry.label, "es"))
            .slice(0, limit)
            .map(({entry}) => ({
                level: entry.level,
                code: entry.code,
                label: entry.label,
                subtitle: entry.subtitle,
            }));
    }

    function placeFeature(level: string, code: string): MapFeature | null {
        const collection = {
            department: hierarchy.departments.features,
            province: hierarchy.provinces.features,
            district: hierarchy.districts.features,
        }[level];
        const codeField = level === "district" ? "ubigeo" : "code";
        return (collection || []).find(
            feature => String(feature.properties[codeField]) === String(code)
        ) || null;
    }

    function setPlaceHighlight(feature: MapFeature | null) {
        placeHighlight = feature;
        const source = getMap()
            && getMap().getSource<import("maplibre-gl").GeoJSONSource>(
                "place-highlight"
            );
        if (source)
            source.setData(feature || emptyCollection);
    }

    function focusPlace(level: string, code: string): boolean {
        const feature = hierarchy && placeFeature(String(level), code);
        if (!getMap() || !feature)
            return false;
        const bounds = boundsOf([feature]);
        if (bounds.isEmpty())
            return false;
        setPlaceHighlight(feature);
        getMap().resize();
        const camera = getMap().cameraForBounds(bounds, {padding: 48});
        camera.zoom = Math.min(camera.zoom, 12);
        getMap().easeTo({...camera, duration: 400});
        return true;
    }

    function clearPlaceHighlight() {
        setPlaceHighlight(null);
    }

    function polygons(
        geometry: import("geojson").Geometry
    ): PolygonCoordinates[] {
        if (geometry.type === "Polygon")
            return [geometry.coordinates];
        if (geometry.type === "MultiPolygon")
            return geometry.coordinates;
        return [];
    }

    function polygonFeature(
        polygon: PolygonCoordinates
    ): import("geojson").Feature<import("geojson").Polygon> {
        return {type: "Feature", properties: {}, geometry: {type: "Polygon", coordinates: polygon}};
    }

    function insidePolygon(point: number[], polygon: PolygonCoordinates) {
        return EduescaleGeo.booleanPointInPolygon(point, polygonFeature(polygon));
    }

    function polygonBounds(polygon: PolygonCoordinates) {
        const [minX, minY, maxX, maxY] = EduescaleGeo.bbox(polygonFeature(polygon));
        return {minX, minY, maxX, maxY};
    }

    function boundsIntersect(left: ReturnType<typeof polygonBounds>, right: ReturnType<typeof polygonBounds>) {
        return left.minX <= right.maxX && left.maxX >= right.minX
            && left.minY <= right.maxY && left.maxY >= right.minY;
    }

    function polygonIntersects(left: PolygonCoordinates, right: PolygonCoordinates) {
        return EduescaleGeo.booleanIntersects(polygonFeature(left), polygonFeature(right));
    }

    function districtSuggestionsForAreas(areas: unknown[]) {
        if (!Array.isArray(areas) || areas.length === 0)
            return Promise.reject(new Error("No hay áreas de alcance para analizar."));

        const areaPolygons: Array<{
            polygon: PolygonCoordinates;
            bounds: ReturnType<typeof polygonBounds>;
        }> = [];
        function addGeometry(geometry: unknown) {
            if (!geometry || typeof geometry !== "object" || !("type" in geometry))
                throw new Error("El área de alcance no contiene geometrías válidas.");
            const geometryPolygons = polygons(geometry as MapGeometry);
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
            if (area && typeof area === "object" && "type" in area
                    && area.type === "FeatureCollection"
                    && "features" in area && Array.isArray(area.features)) {
                for (const feature of area.features) {
                    if (!feature || typeof feature !== "object"
                            || !("geometry" in feature))
                        throw new Error(
                            "El área de alcance contiene una geometría inválida."
                        );
                    addGeometry(feature.geometry);
                }
            } else if (area && typeof area === "object" && "type" in area
                    && area.type === "Feature" && "geometry" in area) {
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

    function interiorPoint(
        geometry: import("geojson").Geometry
    ): MapCoordinate | null {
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
                        best = [
                            (crossings[i] + crossings[i + 1]) / 2,
                            y
                        ] as MapCoordinate;
                    }
                }
            }
        }
        return best;
    }

    function applySelection(codes: string[]) {
        const availableCodes = new Set(currentFeatures.map(featureCode));
        const nextCodes = new Set(
            codes.map(String).filter(code => availableCodes.has(code))
        );
        for (const code of appliedSelectedCodes) {
            if (!nextCodes.has(code))
                getMap().setFeatureState(
                    {source: "boundaries", sourceLayer: tileLayer, id: code},
                    {selected: false}
                );
        }
        for (const code of nextCodes) {
            if (!appliedSelectedCodes.has(code))
                getMap().setFeatureState(
                    {source: "boundaries", sourceLayer: tileLayer, id: code},
                    {selected: true}
                );
        }
        selectedCodes = nextCodes;
        appliedSelectedCodes = new Set(nextCodes);
    }

    function reportMapReady(requestId: number) {
        if (currentRequestId !== requestId)
            return;
        getBridge().reportMapReady(
            currentLevel,
            currentFeatures.length,
            requestId,
            getMap().getZoom(),
            JSON.stringify(getMap().getBounds().toArray()),
            getMap().getMinZoom()
        );
    }

    function setSelectedCodes(codes: string[]) {
        if (!getMap() || !Array.isArray(codes))
            return;
        currentSelectionCodes = codes.map(String);
        if (!getMap().getSource("boundaries")) {
            selectedCodes = new Set(currentSelectionCodes);
            return;
        }
        applySelection(currentSelectionCodes);
    }

    function setMapView(
        level: string,
        parentCodes: string[],
        codes: string[],
        requestId: number
    ) {
        if (!getMap())
            return;
        currentLevel = String(level);
        currentSelectionCodes = codes.map(String);
        currentRequestId = Number(requestId);
        getVisibleFeatures(currentLevel, parentCodes)
            .then(features => {
                if (currentRequestId !== Number(requestId))
                    return;
                const map = getMap();
                currentFeatures = features;
                selectedCodes = new Set();
                appliedSelectedCodes = new Set();
                if (!map.getSource("boundaries"))
                    return;
                map.removeFeatureState({source: "boundaries", sourceLayer: tileLayer});
                applyLevelFilter();
                applySelection(currentSelectionCodes);
                map.once("moveend", () => {
                    if (currentRequestId !== Number(requestId))
                        return;
                    reportMapReady(currentRequestId);
                });
                fitFeatures(features);
            })
            .catch(reportError);
    }

    function selectBoundary(code: string) {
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
        getMap().setFeatureState(
            {source: "boundaries", sourceLayer: tileLayer, id: normalizedCode},
            {selected: selectedCodes.has(normalizedCode)}
        );
        getBridge().setSelectionFromWeb(
            currentLevel,
            JSON.stringify(Array.from(selectedCodes))
        );
    };


    // Fija el distrito como origen del viaje sin alterar la selección.
    function setOriginBoundary(code: string) {
        if (!getMap() || !getBridge() || !getTravel().enabled || currentLevel !== "district")
            return;
        const feature = currentFeatures.find(item => featureCode(item) === String(code));
        if (!feature)
            return;
        getTravel().setDistrictOrigin(feature, interiorPoint(feature.geometry))
            .catch(error => getBridge().reportTravelError(String(error)));
    }

    function restoreAfterStyle(isCurrent: () => boolean) {
        selectedCodes = new Set();
        appliedSelectedCodes = new Set();
        if (!isCurrent() || !getMap().getSource("boundaries"))
            return;
        applyLevelFilter();
        applySelection(currentSelectionCodes);
    }

    const controller: BoundaryController = {
        setHierarchy(value) { hierarchy = value; placeEntries = null; },
        get level() { return currentLevel; },
        get placeHighlight() { return placeHighlight || emptyCollection; },
        searchPlaces, focusPlace, clearPlaceHighlight,
        searchCandidates() {
            return hierarchy ? placeIndex().map(({level, code, label, subtitle}) =>
                ({level, code, label, subtitle})) : [];
        },
        get features() { return currentFeatures.slice(); },
        get provinces() { return hierarchy && hierarchy.provinces; },
        departmentFeatures() { return normalizeFeatures(hierarchy.departments.features, "department"); },
        featureCode, normalizeFeatures, getVisibleFeatures, polygons,
        insidePolygon, interiorPoint, districtSuggestionsForAreas,
        setSelectedCodes, setMapView,
        selectBoundary, setOriginBoundary, restoreAfterStyle
    };
    return Object.freeze(controller);
};
