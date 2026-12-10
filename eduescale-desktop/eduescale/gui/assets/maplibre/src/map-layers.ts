function addBoundaryLayers(
    map: import("maplibre-gl").Map,
    boundaries: BoundaryController,
    schoolLayer: SchoolLayer,
    travelLayer: TravelLayer
) {
    for (const layer of map.getStyle().layers) {
        if (layer.type === "symbol")
            map.setLayoutProperty(layer.id, "visibility", "none");
    }
    const initialFilter = [
        "in", ["get", "mapId"],
        ["literal", boundaries.departmentFeatures().map(boundaries.featureCode)]
    ] as MapFilter;
    map.addSource("boundaries", {
        type: "vector",
        url: "pmtiles://limites",
        promoteId: {boundaries: "mapId"}
    });
    map.addLayer({
        id: "boundary-fill",
        type: "fill",
        source: "boundaries",
        "source-layer": "boundaries",
        filter: initialFilter,
        paint: {
            "fill-color": [
                "case",
                ["boolean", ["feature-state", "selected"], false],
                "#176B50",
                ["==", ["get", "boundary_quality"], "official"],
                "#E8EFEB",
                "#F3E7C8"
            ],
            "fill-opacity": [
                "case",
                ["boolean", ["feature-state", "selected"], false],
                0.5,
                0
            ]
        }
    });
    map.addLayer({
        id: "boundary-outline",
        type: "line",
        source: "boundaries",
        "source-layer": "boundaries",
        filter: initialFilter,
        paint: {
            "line-color": [
                "case",
                ["boolean", ["feature-state", "selected"], false],
                "#104B39",
                ["==", ["get", "boundary_quality"], "official"],
                "#7E9188",
                "#B67A15"
            ],
            "line-width": [
                "interpolate",
                ["linear"],
                ["zoom"],
                2,
                [
                    "case",
                    ["boolean", ["feature-state", "selected"], false],
                    1.6,
                    0.35
                ],
                7,
                [
                    "case",
                    ["boolean", ["feature-state", "selected"], false],
                    1.6,
                    1
                ]
            ]
        }
    });
    map.addLayer({
        id: "boundary-labels",
        type: "symbol",
        source: "boundaries",
        "source-layer": "labels",
        filter: ["all", initialFilter, ["!=", ["get", "mapLevel"], "district"]],
        layout: {
            "symbol-placement": "point",
            "text-field": ["get", "mapLabel"],
            "text-font": ["Noto Sans Regular"],
            "text-size": [
                "match",
                ["get", "mapLevel"],
                "department",
                12,
                "province",
                11,
                9
            ],
            "text-anchor": "center",
            "text-max-width": 9,
            "text-allow-overlap": true,
            "text-ignore-placement": true
        },
        paint: {
            "text-color": "#123B2E",
            "text-halo-color": "#FFFFFF",
            "text-halo-width": 2,
            "text-halo-blur": 0.2
        }
    });
    map.addLayer({
        id: "boundary-district-labels",
        type: "symbol",
        source: "boundaries",
        "source-layer": "labels",
        minzoom: 7,
        filter: ["all", initialFilter, ["==", ["get", "mapLevel"], "district"]],
        layout: {
            "symbol-placement": "point",
            "text-field": ["get", "mapLabel"],
            "text-font": ["Noto Sans Regular"],
            "text-size": 9,
            "text-anchor": "center",
            "text-max-width": 9,
            "text-allow-overlap": true,
            "text-ignore-placement": true
        },
        paint: {
            "text-color": "#123B2E",
            "text-halo-color": "#FFFFFF",
            "text-halo-width": 2,
            "text-halo-blur": 0.2
        }
    });
    map.addSource("place-highlight", {type: "geojson", data: boundaries.placeHighlight});
    map.addLayer({
        id: "place-highlight-fill",
        type: "fill",
        source: "place-highlight",
        paint: {"fill-color": "#F2B705", "fill-opacity": 0.2}
    });
    map.addLayer({
        id: "place-highlight-outline",
        type: "line",
        source: "place-highlight",
        paint: {"line-color": "#B67A15", "line-width": 3}
    });
    map.addSource("travel-area", {
        type: "geojson",
        data: travelLayer.area || {type: "FeatureCollection", features: []}
    });
    map.addLayer({
        id: "travel-area-fill",
        type: "fill",
        source: "travel-area",
        paint: {"fill-color": "#D14333", "fill-opacity": 0.18}
    });
    map.addLayer({
        id: "travel-area-outline",
        type: "line",
        source: "travel-area",
        paint: {"line-color": "#D14333", "line-width": 2}
    });
    map.addSource("travel-road-area", {
        type: "geojson",
        data: travelLayer.roadArea || {type: "FeatureCollection", features: []}
    });
    map.addLayer({
        id: "travel-road-area-fill",
        type: "fill",
        source: "travel-road-area",
        layout: {
            "fill-sort-key": ["-", 4, ["coalesce", ["get", "travelBand"], 4]]
        },
        paint: {
            "fill-color": [
                "match", ["get", "travelBand"],
                1, "#1A9850", 2, "#B6DB6C", 3, "#FDAE61", 4, "#D7191C",
                "#1766D1"
            ],
            "fill-opacity": ["case", ["has", "travelBand"], 0.65, 0.18]
        }
    });
    map.addLayer({
        id: "travel-road-area-outline",
        type: "line",
        source: "travel-road-area",
        paint: {
            "line-color": "#1766D1",
            "line-width": 2,
            "line-opacity": ["case", ["has", "travelBand"], 0, 1]
        }
    });
    map.addSource("travel-road-circle", {
        type: "geojson",
        data: travelLayer.roadCircle || {type: "FeatureCollection", features: []}
    });
    map.addLayer({
        id: "travel-road-circle-outline",
        type: "line",
        source: "travel-road-circle",
        paint: {"line-color": "#7B3FB2", "line-width": 2, "line-dasharray": [3, 2]}
    });
    map.addSource("travel-road-radius", {
        type: "geojson",
        data: travelLayer.roadRadius || {type: "FeatureCollection", features: []}
    });
    map.addLayer({
        id: "travel-road-radius-outline",
        type: "line",
        source: "travel-road-radius",
        paint: {"line-color": "#222222", "line-width": 2}
    });
    map.addSource("schools-live", {
        type: "geojson",
        data: {
            type: "FeatureCollection",
            features: []
        },
        promoteId: "schoolId",
        cluster: schoolLayer.clustering,
        clusterRadius: 48,
        clusterMaxZoom: 15
    });
    map.addLayer({
        id: "school-clusters",
        type: "circle",
        source: "schools-live",
        filter: ["has", "point_count"],
        layout: {
            visibility: (schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible ? "visible" : "none"
        },
        paint: {
            "circle-color": [
                "step",
                ["get", "point_count"],
                "#358B67",
                25,
                "#D28B25",
                100,
                "#B5473B"
            ],
            "circle-radius": [
                "step",
                ["get", "point_count"],
                16,
                10,
                19,
                100,
                24,
                1000,
                30
            ],
            "circle-stroke-color": "#FFFFFF",
            "circle-stroke-width": 2
        }
    });
    map.addLayer({
        id: "school-cluster-count",
        type: "symbol",
        source: "schools-live",
        filter: ["has", "point_count"],
        layout: {
            visibility: (schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible ? "visible" : "none",
            "text-field": ["get", "point_count_abbreviated"],
            "text-font": ["Noto Sans Regular"],
            "text-size": 12,
            "text-allow-overlap": true
        },
        paint: {
            "text-color": "#FFFFFF",
            "text-halo-color": "#176B50",
            "text-halo-width": 1
        }
    });
    map.addLayer({
        id: "school-points",
        type: "circle",
        source: "schools-live",
        filter: ["!", ["has", "point_count"]],
        layout: {
            visibility: (schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible ? "visible" : "none"
        },
        paint: {
            "circle-color": [
                "match",
                ["get", "gestionTipo"],
                "publica",
                "#176B50",
                "parroquial",
                "#6B4E9B",
                "mixta",
                "#167A8B",
                "privada",
                "#D97706",
                "#7B8794"
            ],
            "circle-radius": [
                "interpolate",
                ["linear"],
                ["zoom"],
                3,
                3,
                10,
                7,
                19,
                10
            ],
            "circle-stroke-color": "#FFFFFF",
            "circle-stroke-width": 1.5
        }
    });
    map.addLayer({
        id: "school-level-icons",
        type: "symbol",
        source: "schools-live",
        filter: [
            "all",
            ["!", ["has", "point_count"]],
            ["!=", ["get", "nivelGlifos"], ""]
        ],
        layout: {
            visibility: (schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible ? "visible" : "none",
            "text-field": ["get", "nivelGlifos"],
            "text-font": ["Noto Sans Regular"],
            "text-size": 8,
            "text-anchor": "center",
            "text-max-width": 8,
            "text-allow-overlap": true,
            "text-ignore-placement": true
        },
        paint: {
            "text-color": "#FFFFFF",
            "text-halo-color": "#123B2E",
            "text-halo-width": 0.6
        }
    });
    map.moveLayer("travel-area-fill", "boundary-fill");
    map.moveLayer("travel-road-area-fill", "boundary-fill");
    schoolLayer.markReady();
}

