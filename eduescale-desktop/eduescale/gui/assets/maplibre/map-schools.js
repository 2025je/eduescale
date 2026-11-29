function fitAllSchoolFeatures() {
    if (!schoolFeatures.length)
        return;
    const bounds = new maplibregl.LngLatBounds();
    for (const feature of schoolFeatures)
        bounds.extend(feature.geometry.coordinates);
    map.resize();
    const camera = map.cameraForBounds(bounds, {padding: 48});
    if (schoolFeatures.length === 1)
        camera.zoom = Math.max(camera.zoom, 15);
    if (schoolFitReportTimer !== null)
        clearTimeout(schoolFitReportTimer);
    map.easeTo({...camera, duration: 250});
    schoolFitReportTimer = setTimeout(() => {
        schoolFitReportTimer = null;
        if (bridge) {
            bridge.reportSchoolMapView(
                JSON.stringify(map.getBounds().toArray()),
                map.getZoom()
            );
        }
    }, 300);
}

window.appendSchoolLocations = function(locations) {
    if (!map || !Array.isArray(locations) || !locations.length)
        return;
    const source = map.getSource("schools-live");
    const additions = [];
    for (const location of locations) {
        if (!location || typeof location.schoolId !== "string"
                || !location.schoolId.length
                || !Number.isFinite(location.longitud)
                || !Number.isFinite(location.latitud)
                || Math.abs(location.longitud) > 180
                || Math.abs(location.latitud) > 90
                || schoolFeatureIds.has(location.schoolId))
            continue;
        const feature = {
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
        schoolFeatureIds.add(location.schoolId);
        schoolFeatures.push(feature);
        additions.push(feature);
    }
    if (source && additions.length) {
        source.updateData({add: additions});
    }
};

window.fitSchoolFeatures = function() {
    fitAllSchoolFeatures();
};

window.clearSchoolLocations = function() {
    if (schoolFitReportTimer !== null) {
        clearTimeout(schoolFitReportTimer);
        schoolFitReportTimer = null;
    }
    schoolFeatures = [];
    schoolFeatureIds.clear();
    const source = map && map.getSource("schools-live");
    if (source)
        source.updateData({removeAll: true});
};

function syncSchoolLayerVisibility() {
    if (!map || !schoolLayerReady)
        return;
    for (const layerId of [
        "school-clusters",
        "school-cluster-count",
        "school-points",
        "school-level-icons"
    ]) {
        map.setLayoutProperty(
            layerId,
            "visibility",
            (schoolMode || schoolOverlay) && schoolsVisible ? "visible" : "none"
        );
    }
}

window.setSchoolMode = function(enabled) {
    schoolMode = Boolean(enabled);
    if (!map || !schoolLayerReady)
        return;
    for (const layerId of [
        "boundary-fill",
        "boundary-outline",
        "boundary-labels"
    ]) {
        map.setLayoutProperty(
            layerId,
            "visibility",
            schoolMode ? "none" : "visible"
        );
    }
    syncSchoolLayerVisibility();
    if (schoolMode)
        fitSchoolFeatures();
};

window.setSchoolOverlay = function(enabled) {
    schoolOverlay = Boolean(enabled);
    syncSchoolLayerVisibility();
};

window.setSchoolsVisible = function(visible) {
    schoolsVisible = Boolean(visible);
    syncSchoolLayerVisibility();
    if (!schoolsVisible && map)
        map.getCanvas().style.cursor = "";
};

window.setSchoolClustering = function(enabled) {
    schoolClustering = Boolean(enabled);
    const source = map && map.getSource("schools-live");
    if (source)
        source.setClusterOptions({cluster: schoolClustering});
};

