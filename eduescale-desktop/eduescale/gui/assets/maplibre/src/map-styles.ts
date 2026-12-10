const MAP_STYLES: Record<string, MapStyleConfig> = {
    empty: {type: "empty"},
    liberty: {
        type: "style",
        url: "https://tiles.openfreemap.org/styles/liberty"
    },
    bright: {
        type: "style",
        url: "https://tiles.openfreemap.org/styles/bright"
    },
    positron: {
        type: "style",
        url: "https://tiles.openfreemap.org/styles/positron"
    },
    dark: {
        type: "style",
        url: "https://tiles.openfreemap.org/styles/dark"
    },
    fiord: {
        type: "style",
        url: "https://tiles.openfreemap.org/styles/fiord"
    },
    osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        attribution:
            '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    },
    topographic: {
        type: "raster",
        tiles: [
            "https://a.tile.opentopomap.org/{z}/{x}/{y}.png",
            "https://b.tile.opentopomap.org/{z}/{x}/{y}.png",
            "https://c.tile.opentopomap.org/{z}/{x}/{y}.png"
        ],
        attribution:
            'Kartendaten: © <a href="https://openstreetmap.org/copyright">OpenStreetMap</a>-Mitwirkende, SRTM | Kartendarstellung: © <a href="https://opentopomap.org">OpenTopoMap</a> (<a href="https://creativecommons.org/licenses/by-sa/3.0/">CC-BY-SA</a>)'
    },
    satellite: {
        type: "raster",
        tiles: [
            "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        ],
        attribution:
            'Source: <a href="https://goto.arcgisonline.com/maps/World_Imagery">Esri</a>, Vantor, Earthstar Geographics, and the GIS User Community'
    },
    "pm-light": {type: "protomaps", flavor: "light"},
    "pm-dark": {type: "protomaps", flavor: "dark"},
    "pm-grayscale": {type: "protomaps", flavor: "grayscale"}
};

let offlineMapBase = "";

function setOfflineMapBaseUrl(baseUrl: string) {
    offlineMapBase = String(baseUrl || "").replace(/\/+$/, "");
}

function protomapsStyle(flavor: string): import("maplibre-gl").StyleSpecification {
    return {
        version: 8,
        glyphs: offlineMapBase + "/fonts/{fontstack}/{range}.pbf",
        sprite: offlineMapBase + "/sprites/v4/" + flavor,
        sources: {
            protomaps: {
                type: "vector",
                url: "pmtiles://" + offlineMapBase + "/peru.pmtiles",
                attribution:
                    '<a href="https://protomaps.com">Protomaps</a> © <a href="https://openstreetmap.org">OpenStreetMap</a>'
            }
        },
        layers: basemaps.layers("protomaps", basemaps.namedFlavor(flavor), {lang: "es"})
    };
}

function mapStyleDefinition(
    styleConfig: MapStyleConfig
): string | import("maplibre-gl").StyleSpecification {
    if (styleConfig.type === "empty")
        return {
            version: 8,
            sources: {},
            layers: [{id: "background", type: "background", paint: {"background-color": "#e8edf2"}}]
        };
    if (styleConfig.type === "protomaps")
        return protomapsStyle(styleConfig.flavor);
    if (styleConfig.type === "style")
        return styleConfig.url;

    return {
        version: 8,
        sources: {
            basemap: {
                type: "raster",
                tiles: styleConfig.tiles,
                tileSize: 256,
                attribution: styleConfig.attribution
            }
        },
        layers: [
            {
                id: "basemap",
                type: "raster",
                source: "basemap"
            }
        ]
    };
}

