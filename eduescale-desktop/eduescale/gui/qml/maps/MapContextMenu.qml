pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

// Menú del clic derecho: coordenadas, Google Maps, origen de viaje y visitas.
Menu {
    id: contextRoot
    required property var map
    required property var layerStyles
    property real longitude: 0
    property real latitude: 0
    property string schoolId: ""
    property string schoolName: ""
    property string area: ""
    readonly property string coordinateText:
        latitude.toFixed(6) + ", " + longitude.toFixed(6)

    objectName: "mapContextMenu"

    function copyText(text) {
        clipboardHelper.text = text
        clipboardHelper.selectAll()
        clipboardHelper.copy()
    }

    TextEdit {
        id: clipboardHelper
        visible: false
    }

    MenuItem {
        enabled: false
        text: contextRoot.schoolName.length > 0 ? contextRoot.schoolName
            : contextRoot.area.length > 0 ? contextRoot.area : contextRoot.coordinateText
    }
    MenuSeparator {}
    MenuItem {
        objectName: "contextCopyCoordinates"
        text: "Copiar coordenadas"
        onTriggered: contextRoot.copyText(contextRoot.coordinateText)
    }
    MenuItem {
        objectName: "contextOpenGoogleMaps"
        text: "Abrir en Google Maps"
        onTriggered: Qt.openUrlExternally(
            "https://www.google.com/maps?q=" + contextRoot.latitude + "," + contextRoot.longitude)
    }
    MenuItem {
        text: "Centrar aquí"
        onTriggered: contextRoot.map.centerAt(contextRoot.longitude, contextRoot.latitude)
    }
    MenuItem {
        objectName: "contextTravelOrigin"
        text: "Usar como origen de viaje"
        enabled: contextRoot.map.travelEnabled
        onTriggered: contextRoot.map.setTravelOriginAt(contextRoot.longitude, contextRoot.latitude)
    }
    MenuItem {
        text: "Medir desde aquí"
        onTriggered: contextRoot.map.startMeasureAt(contextRoot.longitude, contextRoot.latitude)
    }
    MenuSeparator { visible: contextRoot.schoolId.length > 0 }
    MenuItem {
        visible: contextRoot.schoolId.length > 0
        height: visible ? implicitHeight : 0
        text: "Marcar colegio como visitado"
        onTriggered: contextRoot.layerStyles.setVisit(contextRoot.schoolId, "visitado")
    }
    MenuItem {
        visible: contextRoot.schoolId.length > 0
        height: visible ? implicitHeight : 0
        text: "Marcar colegio como pendiente"
        onTriggered: contextRoot.layerStyles.setVisit(contextRoot.schoolId, "pendiente")
    }
    MenuItem {
        visible: contextRoot.schoolId.length > 0
        height: visible ? implicitHeight : 0
        text: "Quitar marca de visita"
        onTriggered: contextRoot.layerStyles.setVisit(contextRoot.schoolId, "")
    }
}
