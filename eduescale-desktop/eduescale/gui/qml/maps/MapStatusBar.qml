pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import EduEscale.Gui.Styles 1.0 as EduStyle

// Barra de estado con las coordenadas, el distrito y el colegio bajo el cursor.
Rectangle {
    id: bar
    required property var map

    objectName: "mapStatusBar"
    visible: bar.map.cursorValid || bar.map.liveZoom >= 0
    implicitHeight: Math.round(24 * EduStyle.Style.textScale)
    implicitWidth: statusText.implicitWidth + 16
    radius: EduStyle.Style.controlRadius
    color: EduStyle.Style.surfaceColor
    opacity: EduStyle.Style.highContrast ? 1 : 0.92
    border.color: EduStyle.Style.borderColor
    z: 5

    Label {
        id: statusText
        objectName: "mapStatusText"
        anchors.centerIn: parent
        width: Math.min(implicitWidth, Math.max(0, bar.width - 16))
        elide: Text.ElideRight
        color: EduStyle.Style.textColor
        font.pixelSize: EduStyle.Style.smallFontSize
        text: {
            const parts = []
            if (bar.map.cursorValid) {
                parts.push(bar.map.cursorLatitude.toFixed(5) + ", "
                    + bar.map.cursorLongitude.toFixed(5))
                if (bar.map.cursorArea.length)
                    parts.push(bar.map.cursorArea)
                if (bar.map.cursorSchool.length)
                    parts.push("Colegio: " + bar.map.cursorSchool)
            }
            if (bar.map.liveZoom >= 0)
                parts.push("Zoom " + bar.map.liveZoom.toFixed(1))
            return parts.join("  ·  ")
        }
    }
}
