pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import EduEscale.Gui.Styles 1.0 as EduStyle

// Barra de estado con las coordenadas, el distrito y el colegio bajo el cursor.
Rectangle {
    id: bar
    required property var map

    objectName: "mapStatusBar"
    visible: bar.map.cursorValid
    implicitHeight: 24
    implicitWidth: statusText.implicitWidth + 16
    radius: EduStyle.Style.controlRadius
    color: EduStyle.Style.surfaceColor
    opacity: 0.92
    border.color: EduStyle.Style.borderColor
    z: 5

    Label {
        id: statusText
        objectName: "mapStatusText"
        anchors.centerIn: parent
        width: Math.min(implicitWidth, bar.parent.width - 40)
        elide: Text.ElideRight
        color: EduStyle.Style.textColor
        font.pixelSize: EduStyle.Style.smallFontSize
        text: {
            const parts = [
                bar.map.cursorLatitude.toFixed(5) + ", " + bar.map.cursorLongitude.toFixed(5)
            ]
            if (bar.map.cursorArea.length)
                parts.push(bar.map.cursorArea)
            if (bar.map.cursorSchool.length)
                parts.push("Colegio: " + bar.map.cursorSchool)
            return parts.join("  ·  ")
        }
    }
}
