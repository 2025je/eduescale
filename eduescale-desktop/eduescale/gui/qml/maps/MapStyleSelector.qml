pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

// Editor del estilo del mapa base; el estado vive en DistrictMap.mapStyleSelector.
StyledComboBox {
    id: selector

    required property var map
    required property var webView
    readonly property var styleState: map.mapStyleSelector

    objectName: map.schoolMode ? "liveMapStyleSelector" : "mapStyleSelector"
    Layout.fillWidth: true
    implicitHeight: EduStyle.Style.mapStyleSelectorHeight
    enabled: styleState.enabled
    displayText: styleState.displayText
    textRole: "label"
    valueRole: "styleKey"
    model: styleState.styleModel
    currentIndex: styleState.currentIndex
    onActivated: function(index) {
        styleState.currentIndex = index
        map.savedStyle = ""
        map.scheduleStateSave()
        webView.runJavaScript(
            "window.setMapStyle(" + JSON.stringify(styleState.styleModel.get(index).styleKey) + ")")
    }
}
