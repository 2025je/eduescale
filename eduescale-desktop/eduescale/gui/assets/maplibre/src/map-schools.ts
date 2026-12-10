window.createSchoolLayer = function(getMap, getBridge): SchoolLayer {
    const schoolState = {
        schoolFeatures: [] as Array<
            import("geojson").Feature<
                import("geojson").Point,
                MapProperties
            >
        >,
        schoolFeaturesById: new Map<string, import("geojson").Feature<
            import("geojson").Point, MapProperties
        >>(),
        schoolMode: false,
        schoolOverlay: false,
        schoolsVisible: true,
        schoolVisits: new Map<string, string>(),
        schoolClustering: false,
        schoolLayerReady: false,
        schoolFitReportTimer: null as number | null
    };

    function fitAllSchoolFeatures() {
        if (!schoolState.schoolFeatures.length)
            return;
        const bounds = new maplibregl.LngLatBounds();
        for (const feature of schoolState.schoolFeatures)
            bounds.extend([
                feature.geometry.coordinates[0],
                feature.geometry.coordinates[1]
            ]);
        getMap().resize();
        const camera = getMap().cameraForBounds(bounds, {padding: 48});
        if (schoolState.schoolFeatures.length === 1)
            camera.zoom = Math.max(camera.zoom, 15);
        if (schoolState.schoolFitReportTimer !== null)
            clearTimeout(schoolState.schoolFitReportTimer);
        getMap().easeTo({...camera, duration: 250});
        schoolState.schoolFitReportTimer = setTimeout(() => {
            schoolState.schoolFitReportTimer = null;
            if (getBridge()) {
                getBridge().reportSchoolMapView(
                    JSON.stringify(getMap().getBounds().toArray()),
                    getMap().getZoom()
                );
            }
        }, 300);
    }

    function focusSchool(longitude: number, latitude: number) {
        if (!getMap() || !Number.isFinite(longitude) || !Number.isFinite(latitude))
            return;
        getMap().resize();
        getMap().easeTo({
            center: [longitude, latitude],
            zoom: Math.max(getMap().getZoom(), 16),
            duration: 500
        });
    }

    function appendSchoolLocations(locations: SchoolLocation[]) {
        if (!getMap() || !Array.isArray(locations) || !locations.length)
            return;
        const source = getMap().getSource<import("maplibre-gl").GeoJSONSource>(
            "schools-live"
        );
        const additions: typeof schoolState.schoolFeatures = [];
        const updates: import("maplibre-gl").GeoJSONFeatureDiff[] = [];
        for (const location of locations) {
            if (!location || typeof location.schoolId !== "string"
                    || !location.schoolId.length
                    || !Number.isFinite(location.longitud)
                    || !Number.isFinite(location.latitud)
                    || Math.abs(location.longitud) > 180
                    || Math.abs(location.latitud) > 90)
                continue;
            const existing = schoolState.schoolFeaturesById.get(location.schoolId);
            if (existing) {
                const next: MapProperties = {
                    gestionTipo: location.gestionTipo || existing.properties.gestionTipo,
                    nivelGlifos: location.nivelGlifos ?? existing.properties.nivelGlifos,
                    nombre: location.nombre ?? existing.properties.nombre
                };
                const changed = Object.keys(next).filter(
                    key => next[key] !== existing.properties[key]
                );
                if (changed.length) {
                    Object.assign(existing.properties, next);
                    updates.push({
                        id: location.schoolId,
                        addOrUpdateProperties: changed.map(key => ({key, value: next[key]}))
                    });
                }
                continue;
            }
            const visitStatus = schoolState.schoolVisits.get(location.schoolId);
            const feature: typeof schoolState.schoolFeatures[number] = {
                type: "Feature",
                id: location.schoolId,
                properties: {
                    schoolId: location.schoolId,
                    gestionTipo: location.gestionTipo || "desconocida",
                    nivelGlifos: location.nivelGlifos || "",
                    nombre: location.nombre || "",
                    ...(visitStatus ? {visitStatus} : {})
                },
                geometry: {
                    type: "Point",
                    coordinates: [location.longitud, location.latitud]
                }
            };
            schoolState.schoolFeaturesById.set(location.schoolId, feature);
            schoolState.schoolFeatures.push(feature);
            additions.push(feature);
        }
        if (source && (additions.length || updates.length)) {
            source.updateData({add: additions, update: updates});
        }
    };

    function fitSchoolFeatures() {
        fitAllSchoolFeatures();
    };

    function removeSchoolLocations(ids: string[]) {
        const removed = new Set(ids);
        for (const id of removed)
            schoolState.schoolFeaturesById.delete(id);
        schoolState.schoolFeatures = schoolState.schoolFeatures.filter(
            feature => !removed.has(String(feature.id))
        );
        const source = getMap()
            && getMap().getSource<import("maplibre-gl").GeoJSONSource>("schools-live");
        if (source && removed.size)
            source.updateData({remove: Array.from(removed)});
    }

    function clearSchoolLocations() {
        if (schoolState.schoolFitReportTimer !== null) {
            clearTimeout(schoolState.schoolFitReportTimer);
            schoolState.schoolFitReportTimer = null;
        }
        schoolState.schoolFeatures = [];
        schoolState.schoolFeaturesById.clear();
        const source = getMap()
            && getMap().getSource<import("maplibre-gl").GeoJSONSource>(
                "schools-live"
            );
        if (source)
            source.updateData({removeAll: true});
    };

    function syncSchoolLayerVisibility() {
        if (!getMap() || !schoolState.schoolLayerReady)
            return;
        for (const layerId of [
            "school-clusters",
            "school-cluster-count",
            "school-points",
            "school-level-icons",
            "school-labels",
            "school-visits"
        ]) {
            getMap().setLayoutProperty(
                layerId,
                "visibility",
                (schoolState.schoolMode || schoolState.schoolOverlay) && schoolState.schoolsVisible ? "visible" : "none"
            );
        }
    }

    function setSchoolMode(enabled: boolean) {
        schoolState.schoolMode = Boolean(enabled);
        if (!getMap() || !schoolState.schoolLayerReady)
            return;
        for (const layerId of [
            "boundary-fill",
            "boundary-outline",
            "boundary-labels",
            "boundary-district-labels"
        ]) {
            getMap().setLayoutProperty(
                layerId,
                "visibility",
                schoolState.schoolMode ? "none" : "visible"
            );
        }
        syncSchoolLayerVisibility();
        if (schoolState.schoolMode)
            fitSchoolFeatures();
    };

    function setSchoolOverlay(enabled: boolean) {
        schoolState.schoolOverlay = Boolean(enabled);
        syncSchoolLayerVisibility();
    };

    function setSchoolsVisible(visible: boolean) {
        schoolState.schoolsVisible = Boolean(visible);
        syncSchoolLayerVisibility();
        if (!schoolState.schoolsVisible && getMap())
            getMap().getCanvas().style.cursor = "";
    };

    function setSchoolClustering(enabled: boolean) {
        schoolState.schoolClustering = Boolean(enabled);
        const source = getMap()
            && getMap().getSource<import("maplibre-gl").GeoJSONSource>(
                "schools-live"
            );
        if (source)
            source.setClusterOptions({cluster: schoolState.schoolClustering});
    };


    function setSchoolVisits(statuses: Record<string, string>) {
        const next = new Map<string, string>();
        for (const [schoolId, status] of Object.entries(statuses || {}))
            next.set(schoolId, status);
        const updates: import("maplibre-gl").GeoJSONFeatureDiff[] = [];
        for (const [schoolId, feature] of schoolState.schoolFeaturesById) {
            const status = next.get(schoolId);
            if (status === schoolState.schoolVisits.get(schoolId))
                continue;
            if (status)
                feature.properties.visitStatus = status;
            else
                delete feature.properties.visitStatus;
            updates.push(status
                ? {id: schoolId, addOrUpdateProperties: [{key: "visitStatus", value: status}]}
                : {id: schoolId, removeProperties: ["visitStatus"]});
        }
        schoolState.schoolVisits = next;
        const source = getMap()
            && getMap().getSource<import("maplibre-gl").GeoJSONSource>("schools-live");
        if (source && updates.length)
            source.updateData({update: updates});
    }

    return Object.freeze({
        get features() { return schoolState.schoolFeatures.slice(); },
        get mode() { return schoolState.schoolMode; },
        get overlay() { return schoolState.schoolOverlay; },
        get visible() { return schoolState.schoolsVisible; },
        get clustering() { return schoolState.schoolClustering; },
        get ready() { return schoolState.schoolLayerReady; },
        markReady() { schoolState.schoolLayerReady = true; },
        appendSchoolLocations, removeSchoolLocations, fitSchoolFeatures, focusSchool, clearSchoolLocations,
        setSchoolMode, setSchoolOverlay, setSchoolsVisible, setSchoolClustering, setSchoolVisits
    });
};
