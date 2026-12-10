pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Styles 1.0 as EduStyle

ColumnLayout {
    id: panel
    required property var manager
    readonly property var stateText: ({
        pending: "Pendiente", loading: "Cargando", ready: "Lista", limited: "Limitada", error: "Error"
    })
    objectName: "sourcePanel"
    spacing: 6

    Repeater {
        model: panel.manager.sources

        ColumnLayout {
            id: sourceItem
            required property var modelData
            Layout.fillWidth: true
            spacing: 1

            Label {
                Layout.fillWidth: true
                text: sourceItem.modelData.name
                font.bold: true
                elide: Text.ElideRight
                color: EduStyle.Style.textColor
            }
            Label {
                Layout.fillWidth: true
                text: sourceItem.modelData.type + " · " + sourceItem.modelData.format
                    + " · " + panel.stateText[sourceItem.modelData.state]
                    + (sourceItem.modelData.featureCount >= 0
                        ? " · " + sourceItem.modelData.featureCount + " elementos" : "")
                wrapMode: Text.WordWrap
                color: EduStyle.Style.mutedTextColor
            }
            Label {
                Layout.fillWidth: true
                visible: sourceItem.modelData.error.length > 0
                text: sourceItem.modelData.error
                wrapMode: Text.WordWrap
                color: EduStyle.Style.dangerColor
            }
            Label {
                Layout.fillWidth: true
                text: "Capas: " + (sourceItem.modelData.layers.length
                    ? sourceItem.modelData.layers.join(", ") : "ninguna")
                wrapMode: Text.WordWrap
                color: EduStyle.Style.mutedTextColor
            }
            Label {
                Layout.fillWidth: true
                visible: sourceItem.modelData.updatedAt.length > 0
                text: "Actualizada: " + sourceItem.modelData.updatedAt
                color: EduStyle.Style.mutedTextColor
            }
        }
    }
}
