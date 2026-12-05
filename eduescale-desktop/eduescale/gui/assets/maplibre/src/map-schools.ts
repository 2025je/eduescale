window.createSchoolLayer = function(getMap, getBridge): SchoolLayer {
    const schoolState = {
        schoolFeatures: [] as Array<
            import("geojson").Feature<
                import("geojson").Point,
                MapProperties
            >
        >,
        schoolFeatureIds: new Set(),
        schoolMode: false,
        schoolOverlay: false,
        schoolsVisible: true,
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
        for (const location of locations) {
            if (!location || typeof location.schoolId !== "string"
                    || !location.schoolId.length
                    || !Number.isFinite(location.longitud)
                    || !Number.isFinite(location.latitud)
                    || Math.abs(location.longitud) > 180
                    || Math.abs(location.latitud) > 90
                    || schoolState.schoolFeatureIds.has(location.schoolId))
                continue;
            const feature: typeof schoolState.schoolFeatures[number] = {
                type: "Feature",
                id: location.schoolId,
                properties: {
                    schoolId: location.schoolId,
                    gestionTipo: location.gestionTipo || "desconocida",
                    nivelGlifos: location.nivelGlifos || ""
                },
                geometry: {
                    type: "Point",
                    coordinates: [location.longitud, location.latitud]
                }
            };
            schoolState.schoolFeatureIds.add(location.schoolId);
            schoolState.schoolFeatures.push(feature);
            additions.push(feature);
        }
        if (source && additions.length) {
            source.updateData({add: additions});
        }
    };

    function fitSchoolFeatures() {
        fitAllSchoolFeatures();
    };

    function clearSchoolLocations() {
        if (schoolState.schoolFitReportTimer !== null) {
            clearTimeout(schoolState.schoolFitReportTimer);
            schoolState.schoolFitReportTimer = null;
        }
        schoolState.schoolFeatures = [];
        schoolState.schoolFeatureIds.clear();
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
            "school-level-icons"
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


    return Object.freeze({
        get features() { return schoolState.schoolFeatures.slice(); },
        get mode() { return schoolState.schoolMode; },
        get overlay() { return schoolState.schoolOverlay; },
        get visible() { return schoolState.schoolsVisible; },
        get clustering() { return schoolState.schoolClustering; },
        get ready() { return schoolState.schoolLayerReady; },
        markReady() { schoolState.schoolLayerReady = true; },
        appendSchoolLocations, fitSchoolFeatures, focusSchool, clearSchoolLocations,
        setSchoolMode, setSchoolOverlay, setSchoolsVisible, setSchoolClustering
    });
};
