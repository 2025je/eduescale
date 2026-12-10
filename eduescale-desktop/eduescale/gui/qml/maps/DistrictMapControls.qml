pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

Rectangle {
    id: controlPanel
    required property var map
    required property var mapView
    required property var toggle
    required property var offlinePopup
    required property var travelDialog
    property alias styleSelector: mapStyleSelector
    property alias clusterControl: schoolClusterCheckBox
    objectName: "mapControlPanel"
    anchors.top: toggle.bottom
    anchors.left: parent.left
    anchors.leftMargin: 12
    anchors.topMargin: 8
    width: Math.min(parent.width - 24, 300)
    height: Math.min(
        panelColumn.implicitHeight + 20, parent.height - y - 12)
    radius: EduStyle.Style.cardRadius
    color: EduStyle.Style.surfaceColor
    border.color: EduStyle.Style.borderColor
    visible: map.controlsExpanded
    clip: true
    z: 4

    Flickable {
        objectName: "mapControlScroll"
        anchors.fill: parent
        anchors.margins: 10
        contentWidth: width
        contentHeight: panelColumn.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

    ColumnLayout {
        id: panelColumn
        width: parent.width
        spacing: 8

        ColumnLayout {
            objectName: "mapControlBaseSection"
            Layout.fillWidth: true
            spacing: 6

            Label {
                text: "Mapa base"
                font.bold: true
                color: EduStyle.Style.mutedTextColor
            }

            MapStyleSelector {
                id: mapStyleSelector
                map: controlPanel.map
                webView: controlPanel.mapView
            }

            StyledButton {
                id: offlineMapButton
                objectName: controlPanel.map.schoolMode
                    ? "liveOfflineMapButton" : "selectionOfflineMapButton"
                Layout.fillWidth: true
                visible: controlPanel.map.basemapController !== null
                enabled: controlPanel.map.mapReady
                text: "Mapa offline"
                iconName: "download"
                variant: "map"
                implicitHeight: EduStyle.Style.mapStyleSelectorHeight
                Accessible.name: "Mapa offline"
                onClicked: controlPanel.offlinePopup.open()
            }
        }

        StyledButton {
            objectName: "clearMapDistrictsButton"
            Layout.fillWidth: true
            visible: !controlPanel.map.schoolMode
            enabled: controlPanel.map.selectionCodes.length > 0
            text: "Limpiar distritos"
            Accessible.name: "Limpiar selección de distritos del mapa"
            onClicked: controlPanel.map.clearSelection()
        }

        ColumnLayout {
            id: schoolOptions
            objectName: "mapControlSchoolsSection"
            Layout.fillWidth: true
            spacing: 2
            visible: controlPanel.map.schoolMode || controlPanel.map.schoolOverlayControl

            Label {
                text: "Colegios"
                font.bold: true
                color: EduStyle.Style.mutedTextColor
            }

            StyledCheckBox {
                id: schoolVisibilityCheckBox
                objectName: controlPanel.map.schoolMode
                    ? "liveSchoolVisibilityCheckBox" : "offlineSchoolVisibilityCheckBox"
                Layout.fillWidth: true
                checked: controlPanel.map.schoolLocationsVisible
                enabled: controlPanel.map.mapReady
                text: controlPanel.map.schoolMode
                    ? "Mostrar colegios" : "Mostrar colegios de la base offline"
                Accessible.name: text
                onCheckedChanged: {
                    controlPanel.map.schoolLocationsVisible = checked
                    controlPanel.map.scheduleStateSave()
                    controlPanel.map.syncSchoolsVisible()
                    if (controlPanel.map.schoolOverlayControl)
                        controlPanel.map.offlineSchoolVisibilityChanged(checked)
                }
            }

            StyledCheckBox {
                id: schoolClusterCheckBox
                objectName: controlPanel.map.schoolMode
                    ? "liveSchoolClusterCheckBox" : "selectionSchoolClusterCheckBox"
                Layout.fillWidth: true
                checked: false
                enabled: controlPanel.map.mapReady && controlPanel.map.schoolLocationsVisible
                text: "Agrupar colegios"
                Accessible.name: text
                onCheckedChanged: {
                    controlPanel.map.syncSchoolClustering()
                    controlPanel.map.scheduleStateSave()
                }
            }
        }

        ColumnLayout {
            objectName: "mapControlTravelSection"
            Layout.fillWidth: true
            spacing: 6
            visible: controlPanel.map.travelEnabled

            Label {
                text: "Tiempo de viaje"
                font.bold: true
                color: EduStyle.Style.mutedTextColor
            }

            StyledButton {
                id: travelButton
                objectName: controlPanel.map.schoolMode
                    ? "liveTravelButton" : "selectionTravelButton"
                Layout.fillWidth: true
                enabled: controlPanel.map.mapReady
                text: "Configurar tiempo de viaje"
                iconName: "schedule"
                variant: "map"
                implicitHeight: EduStyle.Style.mapStyleSelectorHeight
                onClicked: controlPanel.travelDialog.open()
            }

            Label {
                Layout.fillWidth: true
                visible: controlPanel.map.waitingForTravelOrigin
                wrapMode: Text.WordWrap
                text: "Haz clic en el mapa para elegir el origen."
                color: EduStyle.Style.textColor
            }
        }

        Item { Layout.fillHeight: true }
    }
    }
}

