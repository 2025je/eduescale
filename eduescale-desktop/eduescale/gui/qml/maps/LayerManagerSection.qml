pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0

ColumnLayout {
    id: section
    required property var map
    property var layerStyles: null
    readonly property var manager: map.stateStore ? map.stateStore.layerManager : null
    property bool expanded: false
    property bool showSources: false
    objectName: "layerManagerSection"
    visible: !!manager
    spacing: 6

    ColumnLayout {
        Layout.fillWidth: true
        visible: section.expanded && !!section.manager
        spacing: 8

        Loader {
            Layout.fillWidth: true
            active: section.expanded && !!section.manager
            sourceComponent: ColumnLayout {
                spacing: 8

                SavedViewsPanel {
                    Layout.fillWidth: true
                    manager: section.manager
                    map: section.map
                }

                LayersPanel {
                    Layout.fillWidth: true
                    manager: section.manager
                }

                LayerProperties {
                    Layout.fillWidth: true
                    manager: section.manager
                    layerStyles: section.layerStyles
                    map: section.map
                }

                StyledButton {
                    Layout.fillWidth: true
                    text: section.showSources ? "Ocultar fuentes de datos" : "Fuentes de datos"
                    variant: "map"
                    Accessible.name: text
                    onClicked: section.showSources = !section.showSources
                }

                SourcePanel {
                    Layout.fillWidth: true
                    visible: section.showSources
                    manager: section.manager
                }
            }
        }
    }
}
