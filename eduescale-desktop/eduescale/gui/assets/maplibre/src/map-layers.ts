const VISIT_ICON_COLORS: Record<string, string> = {
    visitado: "#1A9850",
    pendiente: "#D97706",
    observaciones: "#7B3FB2"
};

const SCHOOL_MANAGEMENT_COLORS: import("maplibre-gl").ExpressionSpecification = [
    "match",
    ["get", "gestionTipo"],
    "publica", "#176B50",
    "parroquial", "#6B4E9B",
    "mixta", "#167A8B",
    "privada", "#D97706",
    "#7B8794"
];

// Prioridad: secundaria, primaria, inicial; el resto en gris.
const levelTag = (glyph: string): import("maplibre-gl").ExpressionSpecification =>
    ["in", ` · ${glyph} · `, ["concat", " · ", ["get", "nivelGlifos"], " · "]];
const SCHOOL_LEVEL_COLORS: import("maplibre-gl").ExpressionSpecification = [
    "case",
    levelTag("S"), "#1766D1",
    levelTag("P"), "#176B50",
    levelTag("I"), "#D97706",
    "#7B8794"
];

// Python valida y entrega los estilos; aquí solo se aplican al mapa.
let activeLayerStyles: LayerStyles | null = null;
// Zoom y grosor (en px) de cada clase vial; el estilo del usuario los multiplica.
const ROAD_WIDTHS: [string, [number, number, number, number], "major" | "secondary" | "minor"][] = [
    ["road-major", [8, 1.2, 14, 3.5], "major"],
    ["road-secondary", [10, 0.8, 14, 2.4], "secondary"],
    ["road-minor", [12, 0.5, 14, 1.6], "minor"]
];

function drawVisitIcon(status: string): ImageData {
    const size = 28;
    const canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    const context = canvas.getContext("2d");
    const color = VISIT_ICON_COLORS[status];
    context.lineCap = "round";
    context.lineJoin = "round";
    context.fillStyle = "#FFFFFF";
    context.strokeStyle = color;
    context.lineWidth = 2.5;
    context.beginPath();
    context.arc(14, 14, 11, 0, Math.PI * 2);
    context.fill();
    context.stroke();
    context.beginPath();
    if (status === "visitado") {
        context.moveTo(8.5, 14.5);
        context.lineTo(12.5, 18.5);
        context.lineTo(19.5, 10);
    } else if (status === "pendiente") {
        context.moveTo(14, 7.5);
        context.lineTo(14, 14);
        context.lineTo(18.5, 16.5);
    } else {
        context.moveTo(9, 10);
        context.lineTo(19, 10);
        context.moveTo(9, 14);
        context.lineTo(19, 14);
        context.moveTo(9, 18);
        context.lineTo(15, 18);
    }
    context.stroke();
    return context.getImageData(0, 0, size, size);
}

function registerVisitIcons(map: import("maplibre-gl").Map) {
    for (const status of Object.keys(VISIT_ICON_COLORS)) {
        const id = "visit-" + status;
        if (!map.hasImage(id))
            map.addImage(id, drawVisitIcon(status), {pixelRatio: 2});
    }
}

function applyLayerStyles(map: import("maplibre-gl").Map) {
    if (!map || !activeLayerStyles || !map.getLayer("school-points"))
        return;
    const styles = activeLayerStyles;
    const selected: import("maplibre-gl").ExpressionSpecification =
        ["boolean", ["feature-state", "selected"], false];
    const size = styles.schools.size;
    map.setPaintProperty("school-points", "circle-radius", [
        "interpolate", ["linear"], ["zoom"], 3, 3 * size, 10, 7 * size, 19, 10 * size
    ]);
    map.setPaintProperty(
        "school-points", "circle-color",
        styles.schools.colorMode === "uniform" ? styles.schools.color
            : styles.schools.colorMode === "nivel" ? SCHOOL_LEVEL_COLORS : SCHOOL_MANAGEMENT_COLORS
    );
    map.setLayoutProperty(
        "school-labels", "text-field", styles.schools.labels ? ["get", "nombre"] : ""
    );
    map.setLayoutProperty("school-labels", "text-offset", [0, 0.8 + size * 0.5]);
    map.setFilter("school-visits", styles.visits.visible
        ? ["all", ["!", ["has", "point_count"]], ["has", "visitStatus"]]
        : ["==", 1, 0]);
    map.setLayoutProperty("school-visits", "icon-size", Math.min(1.4, 0.6 + size * 0.3));
    map.setPaintProperty("boundary-fill", "fill-color", [
        "case", ["==", ["get", "boundary_quality"], "official"], "#E8EFEB", "#F3E7C8"
    ]);
    map.setPaintProperty("boundary-fill", "fill-opacity", 0);
    map.setPaintProperty("boundary-selected-fill", "fill-color", styles.selectedDistricts.fillColor);
    map.setPaintProperty("boundary-selected-fill", "fill-opacity", scaleOpacity("boundary-selected-fill", [
        "case", selected, styles.selectedDistricts.fillOpacity, 0
    ]));
    map.setPaintProperty("boundary-selected-outline", "line-color", styles.selectedDistricts.outlineColor);
    map.setPaintProperty("boundary-selected-outline", "line-width", [
        "case", selected, styles.selectedDistricts.outlineWidth, 0
    ]);
    map.setPaintProperty("boundary-outline", "line-color", [
        "case", ["==", ["get", "boundary_quality"], "official"], styles.districts.outlineColor, "#B67A15"
    ]);
    const width = styles.districts.outlineWidth;
    map.setPaintProperty("boundary-outline", "line-width", [
        "interpolate", ["linear"], ["zoom"], 2, 0.35 * width, 7, width
    ]);
    map.setPaintProperty("route-line", "line-color", styles.routes.color);
    for (const [id, widths, kind] of ROAD_WIDTHS) {
        const scale = styles.roads[kind + "Width" as "majorWidth"];
        map.setPaintProperty(id, "line-color", styles.roads[kind + "Color" as "majorColor"]);
        map.setPaintProperty(id, "line-width", [
            "interpolate", ["linear"], ["zoom"],
            widths[0], widths[1] * scale, widths[2], widths[3] * scale
        ]);
    }
    map.setPaintProperty("route-line", "line-width", styles.routes.width);
    map.setLayoutProperty(
        "route-label", "text-field", styles.routes.showLabel ? ["get", "label"] : ""
    );
    map.setPaintProperty("travel-area-fill", "fill-color", styles.reach.color);
    map.setPaintProperty(
        "travel-area-fill", "fill-opacity", scaleOpacity("travel-area-fill", styles.reach.opacity)
    );
    map.setPaintProperty("travel-area-outline", "line-color", styles.reach.color);
    map.setPaintProperty("travel-road-area-fill", "fill-color", [
        "match", ["get", "travelBand"],
        1, styles.reach.band1, 2, styles.reach.band2,
        3, styles.reach.band3, 4, styles.reach.band4,
        "#1766D1"
    ]);
    if (map.getLayer("travel-origin-point")) {
        map.setPaintProperty("travel-origin-point", "circle-color", styles.origin.color);
        map.setPaintProperty("travel-origin-point", "circle-radius", styles.origin.size);
        map.setPaintProperty(
            "travel-origin-point", "circle-opacity",
            scaleOpacity("travel-origin-point", styles.origin.opacity)
        );
        map.setPaintProperty(
            "travel-origin-point", "circle-stroke-opacity",
            scaleOpacity("travel-origin-point", styles.origin.opacity)
        );
    }
    map.setPaintProperty("travel-road-area-fill", "fill-opacity", scaleOpacity("travel-road-area-fill", [
        "case", ["has", "travelBand"], Math.min(0.95, styles.reach.opacity * 3.6),
        styles.reach.opacity
    ]));
}

function storeLayerStyles(map: import("maplibre-gl").Map | null, styles: LayerStyles) {
    activeLayerStyles = styles;
    if (map)
        applyLayerStyles(map);
}

// Opacidad por capa lógica para los fills cuyo estilo ya es una expresión.
const EXPRESSION_FILLS = ["boundary-selected-fill", "travel-area-fill", "travel-road-area-fill", "travel-origin-point"];
const opacityScales = new Map<string, number>();
// Última orden recibida de Python por clave; se repite al reconstruir el estilo.
const layerOps = new Map<string, LayerOp>();
const derivedLayerSpecs = new Map<string, import("maplibre-gl").LayerSpecification>();
let layerOrder: string[] = [];

function scaleOpacity(id: string, expression: unknown): any {
    const scale = opacityScales.get(id) ?? 1;
    return scale === 1 ? expression : ["*", scale, expression];
}

function runLayerOp(map: import("maplibre-gl").Map, op: LayerOp) {
    switch (op.op) {
    case "add":
        if (!map.getLayer(op.spec.id))
            map.addLayer(op.spec);
        break;
    case "remove":
        if (map.getLayer(op.id))
            map.removeLayer(op.id);
        break;
    case "paint":
        if (
            EXPRESSION_FILLS.includes(op.id)
            && (op.property === "fill-opacity" || op.property === "circle-opacity")
        ) {
            opacityScales.set(op.id, Number(op.value));
            applyLayerStyles(map);
        } else if (map.getLayer(op.id)) {
            map.setPaintProperty(op.id, op.property, op.value);
        }
        break;
    case "layout":
        if (map.getLayer(op.id))
            map.setLayoutProperty(op.id, op.property, op.value);
        break;
    case "filter":
        if (map.getLayer(op.id))
            map.setFilter(op.id, op.filter);
        break;
    }
}

function runLayerOrder(map: import("maplibre-gl").Map) {
    for (const id of layerOrder) {
        if (map.getLayer(id))
            map.moveLayer(id);
    }
}

// Python decide qué cambiar; aquí solo se aplica y se recuerda para reconstrucciones.
function runLayerOps(map: import("maplibre-gl").Map | null, ops: LayerOp[]) {
    for (const op of ops) {
        if (op.op === "order") {
            layerOrder = op.ids;
        } else if (op.op === "add") {
            derivedLayerSpecs.set(op.spec.id, op.spec);
        } else if (op.op === "remove") {
            derivedLayerSpecs.delete(op.id);
            for (const key of [...layerOps.keys()].filter(k => k.split("|")[1] === op.id))
                layerOps.delete(key);
        } else {
            const property = "property" in op ? op.property : "";
            layerOps.set(op.op + "|" + op.id + "|" + property, op);
        }
        if (!map)
            continue;
        try {
            if (op.op === "order")
                runLayerOrder(map);
            else
                runLayerOp(map, op);
        } catch (error) {
            console.error("applyLayerOps", op.op, error);
        }
    }
}

function replayLayerOps(map: import("maplibre-gl").Map) {
    for (const spec of derivedLayerSpecs.values())
        runLayerOp(map, {op: "add", spec});
    for (const op of layerOps.values()) {
        try {
            runLayerOp(map, op);
        } catch (error) {
            console.error("replayLayerOps", op.op, error);
        }
    }
    runLayerOrder(map);
}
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
        id: "boundary-selected-fill",
        type: "fill",
        source: "boundaries",
        "source-layer": "boundaries",
        filter: initialFilter,
        paint: {
            "fill-color": "#176B50",
            "fill-opacity": ["case", ["boolean", ["feature-state", "selected"], false], 0.5, 0]
        }
    });
    map.addLayer({
        id: "boundary-selected-outline",
        type: "line",
        source: "boundaries",
        "source-layer": "boundaries",
        filter: initialFilter,
        paint: {
            "line-color": "#104B39",
            "line-width": ["case", ["boolean", ["feature-state", "selected"], false], 1.6, 0]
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
    map.addSource("road-network", {
        type: "vector",
        tiles: ["eduescale-map://roads/{z}/{x}/{y}.mvt"],
        minzoom: 8,
        maxzoom: 14
    });
    // Python decide la visibilidad (capa Carreteras); oculta no se piden teselas.
    for (const [id, classes, minzoom, color, widths] of [
        ["road-major", ["<=", ["get", "road_class"], 2], 8, "#B45309", [8, 1.2, 14, 3.5]],
        ["road-secondary", ["all", [">=", ["get", "road_class"], 3], ["<=", ["get", "road_class"], 4]], 10, "#D97706", [10, 0.8, 14, 2.4]],
        ["road-minor", [">=", ["get", "road_class"], 5], 12, "#8A9490", [12, 0.5, 14, 1.6]]
    ] as const) {
        map.addLayer({
            id,
            type: "line",
            source: "road-network",
            "source-layer": "edges",
            minzoom,
            filter: classes as unknown as import("maplibre-gl").FilterSpecification,
            layout: {"line-cap": "round", "line-join": "round", visibility: "none"},
            paint: {
                "line-color": color,
                "line-opacity": 0.85,
                "line-width": ["interpolate", ["linear"], ["zoom"], ...widths] as any
            }
        });
    }
    map.addSource("school-route", {
        type: "geojson",
        data: travelLayer.route || {type: "FeatureCollection", features: []}
    });
    map.addLayer({
        id: "route-line",
        type: "line",
        source: "school-route",
        layout: {"line-cap": "round", "line-join": "round"},
        paint: {
            "line-color": "#1766D1",
            "line-width": 4,
            "line-opacity": 0.9
        }
    });
    map.addLayer({
        id: "route-label",
        type: "symbol",
        source: "school-route",
        layout: {
            "symbol-placement": "line-center",
            "text-field": ["get", "label"],
            "text-font": ["Noto Sans Regular"],
            "text-size": 12,
            "text-allow-overlap": true,
            "text-ignore-placement": true
        },
        paint: {
            "text-color": "#102A43",
            "text-halo-color": "#FFFFFF",
            "text-halo-width": 2
        }
    });
    map.addSource("travel-origin", {type: "geojson", data: travelLayer.originGeoJson});
    map.addLayer({
        id: "travel-origin-point",
        type: "circle",
        source: "travel-origin",
        paint: {
            "circle-radius": 8,
            "circle-color": "#D14333",
            "circle-stroke-color": "#FFFFFF",
            "circle-stroke-width": 3
        }
    });
    map.addLayer({
        id: "travel-origin-label",
        type: "symbol",
        source: "travel-origin",
        layout: {
            "text-field": ["get", "label"],
            "text-font": ["Noto Sans Regular"],
            "text-size": 12,
            "text-offset": [0, 1.2],
            "text-anchor": "top",
            "text-allow-overlap": true
        },
        paint: {
            "text-color": "#102A43",
            "text-halo-color": "#FFFFFF",
            "text-halo-width": 2
        }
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
            "circle-color": SCHOOL_MANAGEMENT_COLORS,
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
    registerVisitIcons(map);
    const schoolsVisibility = (schoolLayer.mode || schoolLayer.overlay) && schoolLayer.visible
        ? "visible" : "none";
    map.addLayer({
        id: "school-labels",
        type: "symbol",
        source: "schools-live",
        minzoom: 11,
        filter: ["!", ["has", "point_count"]],
        layout: {
            visibility: schoolsVisibility,
            "text-field": "",
            "text-font": ["Noto Sans Regular"],
            "text-size": 11,
            "text-anchor": "top",
            "text-max-width": 10,
            "text-optional": true
        },
        paint: {
            "text-color": "#102A43",
            "text-halo-color": "#FFFFFF",
            "text-halo-width": 1.5
        }
    });
    map.addLayer({
        id: "school-visits",
        type: "symbol",
        source: "schools-live",
        filter: ["all", ["!", ["has", "point_count"]], ["has", "visitStatus"]],
        layout: {
            visibility: schoolsVisibility,
            "icon-image": ["concat", "visit-", ["get", "visitStatus"]],
            "icon-anchor": "bottom-left",
            "icon-offset": [-4, 4],
            "icon-allow-overlap": true,
            "icon-ignore-placement": true
        }
    });
    map.addLayer({
        id: "school-heat",
        type: "heatmap",
        source: "schools-live",
        maxzoom: 15,
        layout: {visibility: "none"},
        paint: {
            "heatmap-weight": ["coalesce", ["get", "point_count"], 1],
            "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 8, 10, 24, 15, 40],
            "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.15, 12, 1],
            "heatmap-color": [
                "interpolate", ["linear"], ["heatmap-density"],
                0, "rgba(255,255,255,0)",
                0.2, "#FFE9A8",
                0.5, "#F59E0B",
                0.8, "#DC2626",
                1, "#7F1D1D"
            ]
        }
    });
    map.addSource("measure", {
        type: "geojson",
        data: {type: "FeatureCollection", features: []}
    });
    map.addLayer({
        id: "measure-line",
        type: "line",
        source: "measure",
        filter: ["==", ["geometry-type"], "LineString"],
        layout: {"line-cap": "round", "line-join": "round"},
        paint: {"line-color": "#7B3FB2", "line-width": 3, "line-dasharray": [2, 1.5]}
    });
    map.addLayer({
        id: "measure-points",
        type: "circle",
        source: "measure",
        filter: ["==", ["geometry-type"], "Point"],
        paint: {
            "circle-color": "#FFFFFF",
            "circle-radius": 5,
            "circle-stroke-color": "#7B3FB2",
            "circle-stroke-width": 2.5
        }
    });
    map.moveLayer("travel-area-fill", "boundary-fill");
    map.moveLayer("travel-road-area-fill", "boundary-fill");
    applyLayerStyles(map);
    replayLayerOps(map);
    schoolLayer.markReady();
}

