import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

StyledDialog {
    id: root
    objectName: "analyticsDialog"
    required property var viewModel
    readonly property var analytics: viewModel.analytics
    title: "Análisis y diagnóstico"
    modal: true
    anchors.centerIn: parent
    width: Math.min(parent.width - 40, 820)
    height: Math.min(parent.height - 40, 650)
    standardButtons: Dialog.NoButton
    onOpened: analytics.refreshResources()
    onClosed: {
        analytics.stopResourceMonitoring()
        analytics.cancel()
    }

    Timer {
        objectName: "resourceDiagnosticsTimer"
        interval: 2000
        repeat: true
        running: root.visible
        onTriggered: root.analytics.refreshResources()
    }

    contentItem: ColumnLayout {
        spacing: 8
        ScrollView {
            id: bodyScroll
            objectName: "analyticsBodyScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            Layout.preferredHeight: formContent.implicitHeight
            Layout.maximumHeight: formContent.implicitHeight
            contentWidth: availableWidth
            clip: true
            ScrollBar.vertical: StyledScrollBar {
                objectName: "analyticsBodyScrollBar"
                policy: ScrollBar.AsNeeded
                visible: bodyScroll.contentHeight > bodyScroll.availableHeight + 1
                interactive: true
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.right: parent.right
            }

            ColumnLayout {
                id: formContent
                width: bodyScroll.availableWidth
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    Label {
                        Layout.fillWidth: true
                        text: "Recursos (cada 2 s)"
                        font.bold: true
                    }
                    StyledButton {
                        objectName: "refreshResourcesButton"
                        text: "Actualizar"
                        Accessible.name: "Actualizar diagnóstico"
                        onClicked: root.analytics.refreshResources()
                    }
                }
                Label {
                    objectName: "resourceDiagnostics"
                    Layout.fillWidth: true
                    text: root.analytics.resourceError.length > 0
                        ? "No se pudieron leer los recursos: " + root.analytics.resourceError
                        : root.analytics.resources
                    color: root.analytics.resourceError.length > 0
                        ? EduStyle.Style.dangerColor : EduStyle.Style.textColor
                    wrapMode: Text.WordWrap
                }
                Label {
                    text: "Análisis de registros (DuckDB)"
                    font.bold: true
                }
                RowLayout {
                    Layout.fillWidth: true
                    StyledComboBox {
                        id: sourceSelector
                        objectName: "analyticsSourceSelector"
                        Layout.fillWidth: true
                        enabled: !root.analytics.running
                        Accessible.name: "Fuente de datos para el análisis"
                        model: ["Base offline seleccionada", "Resultados actuales"]
                    }
                    StyledButton {
                        objectName: "startAnalysisButton"
                        text: "Analizar"
                        enabled: !root.analytics.running
                        onClicked: root.viewModel.startAnalysis(
                            sourceSelector.currentIndex === 0 ? "offline" : "results")
                    }
                }
                Label {
                    Layout.fillWidth: true
                    text: "Los totales cuentan registros u ofertas, no colegios únicos."
                    color: EduStyle.Style.mutedTextColor
                    wrapMode: Text.WordWrap
                }
            }
        }
        ScrollView {
            id: resultsScroll
            objectName: "analyticsResultsScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 60
            Layout.preferredHeight: 160
            contentWidth: availableWidth
            clip: true
            ScrollBar.vertical: StyledScrollBar {
                objectName: "analyticsResultsScrollBar"
                policy: ScrollBar.AsNeeded
                visible: resultsScroll.contentHeight > resultsScroll.availableHeight + 1
                interactive: true
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.right: parent.right
            }
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            StyledTextArea {
                objectName: "analyticsContent"
                text: root.analytics.content
                placeholderText: "Selecciona una fuente y pulsa Analizar."
                readOnly: true
                selectByMouse: true
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
            }
        }
        Label {
            objectName: "analyticsStatus"
            Layout.fillWidth: true
            visible: root.analytics.running || root.analytics.error.length > 0
            text: root.analytics.running ? root.analytics.progressMessage : root.analytics.error
            color: root.analytics.running
                ? EduStyle.Style.mutedTextColor : EduStyle.Style.dangerColor
            wrapMode: Text.WordWrap
        }
        StyledProgressBar {
            objectName: "analyticsProgress"
            Layout.fillWidth: true
            visible: root.analytics.running
            indeterminate: root.analytics.progressIndeterminate
            value: root.analytics.progress
            Accessible.name: "Progreso de lectura de registros"
        }
        RowLayout {
            Layout.fillWidth: true
            StyledButton {
                objectName: "cancelAnalysisButton"
                text: "Cancelar"
                visible: root.analytics.running
                onClicked: root.analytics.cancel()
            }
            Item { Layout.fillWidth: true }
            StyledButton {
                objectName: "closeAnalyticsButton"
                text: "Cerrar"
                onClicked: root.close()
            }
        }
    }
}
