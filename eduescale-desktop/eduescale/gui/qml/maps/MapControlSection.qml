pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Styles 1.0 as EduStyle

// Sección plegable del panel de controles del mapa: mismo encabezado para todas.
ColumnLayout {
    id: section
    property string title: ""
    property bool expanded: true
    default property alias content: body.data
    Layout.fillWidth: true
    spacing: 6

    AbstractButton {
        id: header
        objectName: section.objectName + "Header"
        Layout.fillWidth: true
        implicitHeight: 22
        Accessible.name: section.title
        Accessible.role: Accessible.Button
        onClicked: section.expanded = !section.expanded

        contentItem: RowLayout {
            spacing: 6

            Label {
                Layout.fillWidth: true
                text: section.title
                font.bold: true
                elide: Text.ElideRight
                color: EduStyle.Style.mutedTextColor
            }

            Label {
                text: section.expanded ? "\u25BE" : "\u25B8"
                color: EduStyle.Style.mutedTextColor
            }
        }

        background: Rectangle {
            radius: 4
            color: header.hovered ? EduStyle.Style.subtleSurfaceColor : "transparent"
        }
    }

    ColumnLayout {
        id: body
        Layout.fillWidth: true
        visible: section.expanded
        spacing: 6
    }
}
