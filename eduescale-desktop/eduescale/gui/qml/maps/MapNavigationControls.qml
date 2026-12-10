pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Styles 1.0 as EduStyle

// Zoom, giro y brújula del mapa. Girar: arrastrar la brújula, los botones
// ↺ ↻ o arrastrar el mapa con el botón derecho; clic en la brújula vuelve al norte.
Rectangle {
    id: controls
    required property var map

    objectName: "mapNavigationControls"
    implicitWidth: 44
    implicitHeight: column.implicitHeight + 8
    radius: EduStyle.Style.controlRadius
    color: EduStyle.Style.surfaceColor
    opacity: 0.94
    border.color: EduStyle.Style.borderColor
    z: 5

    component NavButton: Rectangle {
        id: navButton
        required property string glyph
        required property string tip
        signal clicked

        implicitWidth: 36
        implicitHeight: 32
        radius: EduStyle.Style.controlRadius
        color: buttonArea.containsMouse ? EduStyle.Style.borderColor : "transparent"
        Accessible.role: Accessible.Button
        Accessible.name: tip

        Label {
            anchors.centerIn: parent
            text: navButton.glyph
            color: EduStyle.Style.textColor
            font.pixelSize: 18
        }

        MouseArea {
            id: buttonArea
            anchors.fill: parent
            hoverEnabled: true
            onClicked: navButton.clicked()
        }
        ToolTip.visible: buttonArea.containsMouse
        ToolTip.text: tip
        ToolTip.delay: 500
    }

    ColumnLayout {
        id: column
        anchors.centerIn: parent
        spacing: 2

        NavButton {
            objectName: "zoomInButton"
            glyph: "+"
            tip: "Acercar"
            onClicked: controls.map.zoomBy(1)
        }

        NavButton {
            objectName: "zoomOutButton"
            glyph: "−"
            tip: "Alejar"
            onClicked: controls.map.zoomBy(-1)
        }

        NavButton {
            objectName: "measureButton"
            glyph: "📏"
            tip: "Medir distancia (M)"
            onClicked: controls.map.toggleMeasure()
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 1
            color: EduStyle.Style.borderColor
        }

        NavButton {
            objectName: "rotateLeftButton"
            glyph: "↺"
            tip: "Girar a la izquierda"
            onClicked: controls.map.rotateBy(-15)
        }

        NavButton {
            objectName: "rotateRightButton"
            glyph: "↻"
            tip: "Girar a la derecha"
            onClicked: controls.map.rotateBy(15)
        }

        Item {
            id: compass
            objectName: "mapCompass"
            Layout.alignment: Qt.AlignHCenter
            implicitWidth: 36
            implicitHeight: 36
            Accessible.role: Accessible.Button
            Accessible.name: "Brújula: restablecer el norte"

            Rectangle {
                anchors.fill: parent
                radius: width / 2
                color: "transparent"
                border.color: EduStyle.Style.borderColor
                border.width: 1
            }

            // La aguja apunta al norte: gira al revés que el mapa.
            Item {
                id: needle
                objectName: "mapCompassNeedle"
                anchors.fill: parent
                rotation: -controls.map.mapBearing

                Canvas {
                    anchors.fill: parent
                    onPaint: {
                        const ctx = getContext("2d")
                        ctx.reset()
                        const cx = width / 2
                        const cy = height / 2
                        ctx.fillStyle = "#D14333"
                        ctx.beginPath()
                        ctx.moveTo(cx, cy - 13)
                        ctx.lineTo(cx - 5, cy)
                        ctx.lineTo(cx + 5, cy)
                        ctx.closePath()
                        ctx.fill()
                        ctx.fillStyle = "#7E9188"
                        ctx.beginPath()
                        ctx.moveTo(cx, cy + 13)
                        ctx.lineTo(cx - 5, cy)
                        ctx.lineTo(cx + 5, cy)
                        ctx.closePath()
                        ctx.fill()
                    }
                }
            }

            Label {
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.top: parent.top
                anchors.topMargin: -1
                text: "N"
                visible: Math.abs(controls.map.mapBearing) > 1
                color: EduStyle.Style.mutedTextColor
                font.pixelSize: 9
                font.bold: true
            }

            MouseArea {
                id: compassArea
                anchors.fill: parent
                hoverEnabled: true
                property bool dragged: false
                onPressed: dragged = false
                onPositionChanged: mouse => {
                    if (!pressed)
                        return
                    const dx = mouse.x - width / 2
                    const dy = mouse.y - height / 2
                    if (Math.hypot(dx, dy) < 4)
                        return
                    dragged = true
                    // La punta de la aguja sigue al cursor: ese punto queda al norte.
                    controls.map.setBearing(-Math.atan2(dx, -dy) * 180 / Math.PI)
                }
                onClicked: if (!dragged) controls.map.resetBearing()
            }
            ToolTip.visible: compassArea.containsMouse
            ToolTip.text: "Arrastre para girar; clic para ir al norte"
            ToolTip.delay: 500
        }
    }
}
