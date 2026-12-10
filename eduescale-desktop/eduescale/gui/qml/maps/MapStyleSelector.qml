pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

StyledComboBox {
    id: selector

    required property var map
    required property var webView
    property alias styleModel: styles

    objectName: map.schoolMode ? "liveMapStyleSelector" : "mapStyleSelector"
    Layout.fillWidth: true
    implicitHeight: EduStyle.Style.mapStyleSelectorHeight
    enabled: map.mapReady && !map.offlineMode
    displayText: map.offlineMode
        ? (map.basemapController && map.basemapController.available ? "Mapa offline" : "Sin mapa base")
        : currentText
    textRole: "label"
    valueRole: "styleKey"
    model: ListModel {
        id: styles
        ListElement { label: "Estándar OSM"; styleKey: "osm" }
        ListElement { label: "Liberty"; styleKey: "liberty" }
        ListElement { label: "Bright"; styleKey: "bright" }
        ListElement { label: "Positron"; styleKey: "positron" }
        ListElement { label: "Dark"; styleKey: "dark" }
        ListElement { label: "Fiord"; styleKey: "fiord" }
        ListElement { label: "Topográfico"; styleKey: "topographic" }
        ListElement { label: "Satélite"; styleKey: "satellite" }
    }
    onActivated: function(index) {
        map.savedStyle = ""
        map.scheduleStateSave()
        webView.runJavaScript("window.setMapStyle(" + JSON.stringify(styles.get(index).styleKey) + ")")
    }
}
