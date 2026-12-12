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
    implicitWidth: Math.round(44 * EduStyle.Style.textScale)
    implicitHeight: column.implicitHeight + 8
    radius: EduStyle.Style.controlRadius
    color: EduStyle.Style.surfaceColor
    opacity: EduStyle.Style.highContrast ? 1 : 0.94
    border.color: EduStyle.Style.borderColor
    z: 5

    component NavButton: Button {
        id: navButton
        required property string glyph
        required property string tip

        implicitWidth: Math.round(36 * EduStyle.Style.textScale)
        implicitHeight: Math.round(32 * EduStyle.Style.textScale)
        Accessible.name: tip
        hoverEnabled: true

        contentItem: Label {
            text: navButton.glyph
            color: EduStyle.Style.textColor
            font.pixelSize: Math.round(18 * EduStyle.Style.textScale)
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            anchors.fill: parent
            radius: EduStyle.Style.controlRadius
            color: navButton.hovered ? EduStyle.Style.subtleSurfaceColor : "transparent"
            border.width: navButton.activeFocus ? 2 : 0
            border.color: EduStyle.Style.primaryColor
        }
        ToolTip.visible: hovered || activeFocus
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
            activeFocusOnTab: true
            Accessible.onPressAction: controls.map.resetBearing()
            Keys.onSpacePressed: controls.map.resetBearing()
            Keys.onReturnPressed: controls.map.resetBearing()
            Keys.onEnterPressed: controls.map.resetBearing()

            Rectangle {
                anchors.fill: parent
                radius: width / 2
                color: "transparent"
                border.color: compass.activeFocus ? EduStyle.Style.primaryColor : EduStyle.Style.borderColor
                border.width: compass.activeFocus ? 2 : 1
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
            ToolTip.visible: compassArea.containsMouse || compass.activeFocus
            ToolTip.text: "Arrastre para girar; clic para ir al norte"
            ToolTip.delay: 500
        }
    }
}
