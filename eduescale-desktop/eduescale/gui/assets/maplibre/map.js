window.setMapStyle = function(styleName) {
    const styleKey = String(styleName);
    const styleConfig = MAP_STYLES[styleKey];
    if (!styleConfig) {
        reportError(new Error("El estilo de mapa seleccionado no es válido."));
        return;
    }
    if (!map || styleKey === currentMapStyle)
        return;

    currentMapStyle = styleKey;
    const changeId = ++mapStyleChangeId;
    map.once("style.load", () => {
        if (changeId !== mapStyleChangeId)
            return;
        addBoundaryLayers();
        selectedCodes = new Set();
        const source = map.getSource("boundaries");
        const restoreSelection = event => {
            if (event.sourceId !== "boundaries" || !event.isSourceLoaded)
                return;
            map.off("sourcedata", restoreSelection);
            if (changeId === mapStyleChangeId)
                applySelection(currentSelectionCodes);
        };
        map.on("sourcedata", restoreSelection);
        source.setData({
            type: "FeatureCollection",
            features: currentFeatures
        });
        const schoolsSource = map.getSource("schools-live");
        if (schoolFeatures.length)
            schoolsSource.updateData({add: schoolFeatures});
        window.setSchoolMode(schoolMode);
    });
    map.setStyle(mapStyleDefinition(styleConfig));
};

function createMap() {
    map = new maplibregl.Map({
        container: "map",
        center: [-75, -9],
        zoom: 3,
        minZoom: 1,
        maxZoom: 19,
        dragRotate: false,
        pitchWithRotate: false,
        attributionControl: false,
        style: mapStyleDefinition(MAP_STYLES[currentMapStyle])
    });
    map.addControl(
        new maplibregl.AttributionControl({compact: false}),
        "bottom-right"
    );

    map.addControl(
        new maplibregl.NavigationControl({showCompass: false}),
        "top-right"
    );
    popup = new maplibregl.Popup({
        closeButton: false,
        closeOnClick: false,
        offset: 8
    });

    map.on("load", () => {
        addBoundaryLayers();
        setMapView("department", [], [], 0);
    });

    map.on("click", event => {
        if (travelPickMode) {
            const mode = travelPickMode;
            window.pickTravelOrigin("");
            if (mode === "point") {
                setTravelOrigin([event.lngLat.lng, event.lngLat.lat]);
            } else {
                const point = [event.lngLat.lng, event.lngLat.lat];
                findDistrictAtPoint(point).then(district => {
                    const center = district && interiorPoint(district.geometry);
                    if (center) {
                        setTravelOrigin(
                            center, districtTravelLabel(district)
                        );
                    } else {
                        bridge.reportTravelError("No se encontró un distrito en ese punto.");
                    }
                }).catch(error => bridge.reportTravelError(String(error)));
            }
            return;
        }
        if ((schoolMode || schoolOverlay) && schoolsVisible && schoolLayerReady) {
            const clusters = map.queryRenderedFeatures(event.point, {
                layers: ["school-clusters", "school-cluster-count"]
            });
            if (clusters.length) {
                map.easeTo({
                    center: clusters[0].geometry.coordinates,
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
                const screenPoint = map.project(feature.geometry.coordinates);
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
        if (!schoolMode) {
            const boundaries = map.queryRenderedFeatures(event.point, {
                layers: ["boundary-fill"]
            });
            if (boundaries.length)
                window.selectBoundary(featureCode(boundaries[0]));
        }
    });

    map.on("mouseenter", "school-clusters", () => {
        if ((schoolMode || schoolOverlay) && schoolsVisible)
            map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", "school-clusters", () => {
        if ((schoolMode || schoolOverlay) && schoolsVisible)
            map.getCanvas().style.cursor = "";
    });

    map.on("mouseenter", "school-points", () => {
        if ((schoolMode || schoolOverlay) && schoolsVisible)
            map.getCanvas().style.cursor = "pointer";
    });
    map.on("mouseleave", "school-points", () => {
        if ((schoolMode || schoolOverlay) && schoolsVisible)
            map.getCanvas().style.cursor = "";
    });

    map.on("mousemove", "boundary-fill", event => {
        if (schoolMode)
            return;
        const feature = event.features && event.features[0];
        if (!feature || !feature.properties)
            return;
        map.getCanvas().style.cursor = "pointer";
        const properties = feature.properties;
        const label = document.createElement("span");
        label.textContent = currentLevel === "department"
            ? properties.name
            : currentLevel === "province"
            ? properties.name + " · " + properties.department
            : properties.district + " · " + properties.province;
        popup.setLngLat(event.lngLat).setDOMContent(label).addTo(map);
    });

    map.on("mouseleave", "boundary-fill", () => {
        if (!schoolMode)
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
    fetch("../districts_map_hierarchy.json")
        .then(response => {
            if (!response.ok)
                throw new Error(
                    "No se pudo leer la capa geográfica jerárquica local."
                );
            return response.json();
        })
        .then(hierarchyData => {
            if (hierarchyData.metadata.department_count !== 25
                    || hierarchyData.metadata.province_count !== 196
                    || hierarchyData.departments.features.length !== 25
                    || hierarchyData.provinces.features.length !== 196) {
                throw new Error(
                    "La capa geográfica jerárquica está incompleta."
                );
            }
            hierarchy = hierarchyData;
            createMap();
        })
        .catch(reportError);
});
