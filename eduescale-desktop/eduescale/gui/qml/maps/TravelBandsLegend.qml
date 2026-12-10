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
    visible: legend.map.travelEnabled
        && legend.map.travelRoadCheckBox.checked && legend.map.travelBandsCheckBox.checked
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
                    font.pixelSize: 11
                    Layout.fillWidth: true
                }
                Label {
                    objectName: "travelBandsStatus"
                    visible: !legend.map.travelBandsReady
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    color: EduStyle.Style.mutedTextColor
                    text: {
                        const map = legend.map
                        if (!map.travelHasOrigin)
                            return "Elige un punto de partida."
                        if (!map.travelController)
                            return "El cálculo vial no está disponible."
                        if (!map.travelController.roadGraph.supported)
                            return "Las rutas requieren Python 3.12 o superior."
                        if (!map.travelController.roadGraph.available)
                            return "Descarga la red vial para calcular las zonas."
                        if (map.travelMinutes.value > map.travelController.maxRoadAreaMinutes)
                            return "El máximo por carretera es 120 minutos."
                        if (map.travelController.busy)
                            return "Calculando zonas..."
                        if (map.travelController.status.startsWith("No se pudo"))
                            return map.travelController.status
                        return "Esperando cálculo de las zonas..."
                    }
                }
            }
        }
    }
}
