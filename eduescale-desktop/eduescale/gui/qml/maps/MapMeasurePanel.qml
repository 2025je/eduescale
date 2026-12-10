pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Styles 1.0 as EduStyle

// Resultado de la regla de medición; los puntos se dibujan en la capa «Medición».
Rectangle {
    id: panel
    required property var map

    objectName: "mapMeasurePanel"
    visible: map.measuring
    implicitWidth: row.implicitWidth + 24
    implicitHeight: row.implicitHeight + 16
    radius: EduStyle.Style.controlRadius
    color: EduStyle.Style.surfaceColor
    border.color: EduStyle.Style.borderColor
    z: 6

    function formatDistance(meters) {
        if (meters < 1000)
            return Math.round(meters) + " m"
        return (meters / 1000).toLocaleString(Qt.locale("es_PE"), "f", 2) + " km"
    }

    RowLayout {
        id: row
        anchors.centerIn: parent
        spacing: 10

        Label {
            objectName: "mapMeasureLabel"
            text: panel.map.measurePoints < 2
                ? "Haz clic en el mapa para medir"
                : "Distancia: " + panel.formatDistance(panel.map.measureMeters)
                    + " · " + panel.map.measurePoints + " puntos"
            color: EduStyle.Style.textColor
        }

        Button {
            text: "Deshacer"
            enabled: panel.map.measurePoints > 0
            Accessible.name: "Deshacer último punto"
            onClicked: panel.map.undoMeasurePoint()
        }

        Button {
            text: "Limpiar"
            enabled: panel.map.measurePoints > 0
            Accessible.name: "Limpiar medición"
            onClicked: panel.map.clearMeasure()
        }

        Button {
            text: "Terminar"
            Accessible.name: "Terminar medición"
            onClicked: panel.map.setMeasuring(false)
        }
    }
}
