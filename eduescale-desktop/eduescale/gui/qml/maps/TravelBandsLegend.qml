pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Styles 1.0 as EduStyle

// Leyenda de las zonas de tiempo por carretera.
ScrollView {
    id: legend
    required property var map
    required property var layerStyles

    objectName: "travelBandsLegend"
    contentWidth: availableWidth
    clip: true
    visible: legend.map.travelEnabled && legend.map.travelHasOrigin
        && legend.map.travelRoadCheckBox.checked && legend.map.travelBandsCheckBox.checked
        && legend.map.travelBandsReady && legend.map.layerManager
        && legend.map.layerManager.reachVisible
    z: 5

    Loader {
        id: legendContent
        width: legend.availableWidth
        active: legend.visible
        sourceComponent: bandLegendComponent
    }
    readonly property real contentImplicitHeight: legendContent.implicitHeight

    Component {
        id: bandLegendComponent
        Rectangle {
            implicitWidth: 205
            implicitHeight: legendContents.implicitHeight + 20
            radius: EduStyle.Style.cardRadius
            color: EduStyle.Style.surfaceColor
            border.color: EduStyle.Style.borderColor

            ColumnLayout {
                id: legendContents
                anchors.fill: parent
                anchors.margins: 10
                spacing: 4
                Label {
                    text: "Tiempo por carretera"
                    font.bold: true
                    Layout.fillWidth: true
                }
                Repeater {
                    model: [
                        legend.layerStyles.styles.reach.band1 || "#1A9850",
                        legend.layerStyles.styles.reach.band2 || "#B6DB6C",
                        legend.layerStyles.styles.reach.band3 || "#FDAE61",
                        legend.layerStyles.styles.reach.band4 || "#D7191C"
                    ]
                    delegate: RowLayout {
                        id: legendItem
                        required property int index
                        required property string modelData
                        spacing: 6
                        Rectangle { width: 18; height: 12; color: legendItem.modelData }
                        Label {
                            objectName: "travelBandLegendItem"
                            text: "Hasta " + (legend.map.travelMinutes.value * (legendItem.index + 1) / 4) + " min"
                            Layout.fillWidth: true
                        }
                    }
                }
                Label {
                    text: "○  Radio de " + (legend.layerStyles.styles.reach.radiusKm || 5) + " km"
                    Layout.fillWidth: true
                }
                Label {
                    text: "Alcance aproximado"
                    color: EduStyle.Style.mutedTextColor
                    font.pixelSize: EduStyle.Style.captionFontSize
                    Layout.fillWidth: true
                }
            }
        }
    }
}
