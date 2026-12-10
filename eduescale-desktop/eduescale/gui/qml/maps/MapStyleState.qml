import QtQuick

// Estado del estilo base: lo edita el selector de la capa «Mapa base».
QtObject {
    id: state
    required property var map

    property ListModel styleModel: ListModel {
        ListElement { label: "Estándar OSM"; styleKey: "osm" }
        ListElement { label: "Liberty"; styleKey: "liberty" }
        ListElement { label: "Bright"; styleKey: "bright" }
        ListElement { label: "Positron"; styleKey: "positron" }
        ListElement { label: "Dark"; styleKey: "dark" }
        ListElement { label: "Fiord"; styleKey: "fiord" }
        ListElement { label: "Topográfico"; styleKey: "topographic" }
        ListElement { label: "Satélite"; styleKey: "satellite" }
    }
    property int currentIndex: 0
    readonly property int count: styleModel.count
    readonly property string currentValue:
        currentIndex >= 0 && currentIndex < styleModel.count
            ? styleModel.get(currentIndex).styleKey : ""
    readonly property string currentText:
        currentIndex >= 0 && currentIndex < styleModel.count
            ? styleModel.get(currentIndex).label : ""
    readonly property bool enabled: state.map.mapReady && !state.map.offlineMode
    readonly property string displayText: state.map.offlineMode
        ? (state.map.basemapController && state.map.basemapController.available
            ? "Mapa offline" : "Sin mapa base")
        : currentText
    function indexOfValue(key) {
        for (let i = 0; i < styleModel.count; ++i) {
            if (styleModel.get(i).styleKey === key)
                return i
        }
        return -1
    }
}
