const MAP_STYLES = {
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
    }
};

function mapStyleDefinition(styleConfig) {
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

