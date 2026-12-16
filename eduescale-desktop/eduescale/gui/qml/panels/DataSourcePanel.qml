import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

Rectangle {
    id: sourceBar
    required property var viewModel
    required property real windowWidth
    required property int workflowStep
    signal selectOfflineDatabaseRequested
    signal saveOfflineDatabaseRequested
    objectName: "sourceBar"
    Layout.fillWidth: true
    visible: sourceBar.workflowStep === WorkflowStepper.Filters
    implicitHeight: sourceContent.implicitHeight + 20
    radius: EduStyle.Style.cardRadius
    color: EduStyle.Style.surfaceColor
    border.color: EduStyle.Style.borderColor

    ColumnLayout {
        id: sourceContent
        anchors.fill: parent
        anchors.margins: 10
        spacing: 6

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            MaterialSymbol {
                symbolName: "link"
                symbolSize: 16
                symbolColor: EduStyle.Style.primaryColor
            }

            Label {
                id: sourceLabel
                objectName: "sourceLabel"
                Layout.fillWidth: true
                verticalAlignment: Text.AlignVCenter
                wrapMode: Text.WordWrap
                text: '<a href="https://escale.minedu.gob.pe/padron-de-iiee" style="color:'
                    + EduStyle.Style.primaryColor
                    + '">Fuente: Padrón de IIEE de ESCALE</a>'
                textFormat: Text.RichText
                onLinkActivated: link => Qt.openUrlExternally(link)
                palette.link: EduStyle.Style.primaryColor
            }

            Label {
                objectName: "offlineModeLabel"
                visible: sourceBar.viewModel.offlineMode
                text: "Modo offline"
                color: EduStyle.Style.mutedTextColor
            }

            StyledComboBox {
                id: dataSourceCombo
                objectName: "dataSourceCombo"
                Layout.preferredWidth: Math.min(sourceBar.windowWidth < 720 ? 150 : 190, Math.max(130, sourceContent.width * 0.4))
                Layout.minimumWidth: 130
                height: 28
                model: ["ESCALE en línea", "Base offline"]
                currentIndex: sourceBar.viewModel.dataSource === "offline" ? 1 : 0
                enabled: !sourceBar.viewModel.offlineMode && !sourceBar.viewModel.operationRunning && !sourceBar.viewModel.exportRunning
                Accessible.name: "Fuente de datos"
                onActivated: index => sourceBar.viewModel.setDataSource(index === 1 ? "offline" : "online")
            }
        }

        ColumnLayout {
            id: offlineDatabaseControls
            objectName: "offlineDatabaseControls"
            Layout.fillWidth: true
            spacing: 4
            visible: sourceBar.viewModel.dataSource === "offline"
                && sourceBar.workflowStep === WorkflowStepper.Filters

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                StyledButton {
                    objectName: "selectOfflineDatabaseButton"
                    labelObjectName: "selectOfflineDatabaseButtonLabel"
                    iconName: "database"
                    text: "Elegir base"
                    enabled: !sourceBar.viewModel.operationRunning && !sourceBar.viewModel.exportRunning
                    onClicked: sourceBar.selectOfflineDatabaseRequested()
                }

                StyledButton {
                    objectName: "updateOfflineDatabaseButton"
                    labelObjectName: "updateOfflineDatabaseButtonLabel"
                    iconName: "sync"
                    text: "Actualizar base"
                    enabled: !sourceBar.viewModel.offlineMode && !sourceBar.viewModel.operationRunning && !sourceBar.viewModel.exportRunning
                    onClicked: {
                        if (sourceBar.viewModel.offlineDatabaseAvailable)
                            sourceBar.viewModel.updateOfflineDatabase(sourceBar.viewModel.offlineDatabaseUrl);
                        else
                            sourceBar.saveOfflineDatabaseRequested();
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                MaterialSymbol {
                    symbolName: "database"
                    symbolSize: EduStyle.Style.smallFontSize + 2
                    symbolColor: EduStyle.Style.mutedTextColor
                    Layout.alignment: Qt.AlignTop
                }

                Label {
                    objectName: "offlineDatabaseStatsLabel"
                    Layout.fillWidth: true
                    text: sourceBar.viewModel.offlineDatabaseName + " · " + sourceBar.viewModel.offlineDatabaseStats
                    color: EduStyle.Style.mutedTextColor
                    font.pixelSize: EduStyle.Style.smallFontSize
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
            }
        }
    }
}
