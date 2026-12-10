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
    required property var layerStyles

    // Los ajustes de viaje son propiedades de las capas Origen y Áreas alcanzables.
    function showTravelSettings(key) {
        map.controlsExpanded = true
        layersSection.expanded = true
        const manager = map.stateStore ? map.stateStore.layerManager : null
        if (manager)
            manager.selectBuiltin(key)
    }
    objectName: "mapControlPanel"
    anchors.top: toggle.bottom
    anchors.left: parent.left
    anchors.leftMargin: 12
    anchors.topMargin: 8
    property real preferredWidth: 300
    width: Math.max(Math.min(parent.width - 24, 260), Math.min(parent.width - 24, preferredWidth))
    height: Math.min(
        panelColumn.implicitHeight + 20, parent.height - y - 12)
    radius: EduStyle.Style.cardRadius
    color: EduStyle.Style.surfaceColor
    border.color: EduStyle.Style.borderColor
    visible: map.controlsExpanded
    clip: true
    z: 4

    // Borde derecho anclado al panel: arrastrarlo cambia el ancho.
    MouseArea {
        id: resizeHandle
        objectName: "mapControlResizeHandle"
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: 8
        z: 10
        cursorShape: Qt.SizeHorCursor
        acceptedButtons: Qt.LeftButton
        property real startX: 0
        property real startWidth: 0
        onPressed: mouse => {
            startX = mapToItem(null, mouse.x, 0).x
            startWidth = controlPanel.width
        }
        onPositionChanged: mouse => {
            if (!pressed)
                return
            const delta = mapToItem(null, mouse.x, 0).x - startX
            controlPanel.preferredWidth = Math.max(
                260, Math.min(startWidth + delta, controlPanel.parent.width - 24))
        }
        Rectangle {
            anchors.centerIn: parent
            width: 3
            height: 36
            radius: 2
            color: resizeHandle.containsMouse || resizeHandle.pressed
                ? EduStyle.Style.textColor : EduStyle.Style.borderColor
        }
        hoverEnabled: true
        Accessible.name: "Cambiar ancho del panel"
    }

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
        width: parent.width - 14
        spacing: 8

        MapControlSection {
            objectName: "mapControlBaseSection"
            title: "Mapa"

            // El estilo base se elige en las propiedades de la capa «Mapa base».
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

            StyledButton {
                objectName: "clearMapDistrictsButton"
                Layout.fillWidth: true
                visible: !controlPanel.map.schoolMode
                enabled: controlPanel.map.selectionCodes.length > 0
                text: "Limpiar distritos"
                Accessible.name: "Limpiar selección de distritos del mapa"
                onClicked: controlPanel.map.clearSelection()
            }
        }

        MapControlSection {
            id: layersSection
            objectName: "mapControlLayersSection"
            title: "Capas"
            expanded: false
            visible: !!controlPanel.map.stateStore && !!controlPanel.map.stateStore.layerManager

            LayerManagerSection {
                id: layerManagerSection
                Layout.fillWidth: true
                expanded: layersSection.expanded
                layerStyles: controlPanel.layerStyles
                map: controlPanel.map
            }
        }

        Item { Layout.fillHeight: true }
    }
    }
}

