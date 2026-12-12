import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Styles 1.0 as EduStyle

Frame {
    id: root
    objectName: "dashboardHeader"

    property var viewModel: null
    property real textScale: 1
    signal logsRequested()
    signal timingsRequested()
    signal analyticsRequested()
    signal historyRequested()
    signal aboutRequested()
    signal textScaleRequested(real scale)

    padding: 12

    background: Rectangle {
        radius: EduStyle.Style.cardRadius
        color: EduStyle.Style.surfaceColor
        border.color: EduStyle.Style.borderColor
    }

    RowLayout {
        anchors.fill: parent
        spacing: root.width < 700 ? 6 : 12

        Image {
            objectName: "brandLogo"
            visible: root.width >= 700 || root.textScale === 1
            Layout.preferredWidth: 40
            Layout.preferredHeight: 40
            source: "qrc:/eduescale/gui/assets/edutrack-logo.png"
            fillMode: Image.PreserveAspectFit
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            spacing: 2

            Label {
                objectName: "brandTitle"
                Layout.fillWidth: true
                text: "EduEscale"
                elide: Text.ElideRight
                color: EduStyle.Style.textColor
                font.pixelSize: EduStyle.Style.appTitleFontSize
                font.weight: Font.DemiBold
            }

            Label {
                objectName: "brandSubtitle"
                Layout.fillWidth: true
                text: "Panel de control · Instituciones educativas del Perú"
                elide: Text.ElideRight
                color: EduStyle.Style.mutedTextColor
                font.pixelSize: EduStyle.Style.bodyFontSize
                visible: root.width >= 820
            }
        }

        LogsButton {
            objectName: "openLogsButton"
            text: root.width < 950 ? "" : "Registros"
            Layout.alignment: Qt.AlignVCenter
            onClicked: root.logsRequested()
        }

        StyledButton {
            objectName: "openTaskTimingsButton"
            iconName: "schedule"
            text: root.width < 950 ? "" : "Tiempos"
            Accessible.name: "Ver tiempos de tareas"
            ToolTip.visible: hovered
            ToolTip.text: "Ver tiempos de tareas"
            Layout.alignment: Qt.AlignVCenter
            onClicked: root.timingsRequested()
        }

        StyledButton {
            objectName: "openAnalyticsButton"
            iconName: "table_chart"
            text: root.width < 1200 ? "" : "Análisis"
            Accessible.name: "Ver análisis y diagnóstico"
            ToolTip.visible: hovered
            ToolTip.text: "Ver análisis y diagnóstico"
            Layout.alignment: Qt.AlignVCenter
            onClicked: root.analyticsRequested()
        }

        StyledButton {
            objectName: "exportHistoryButton"
            iconName: "assignment"
            text: root.width < 950 ? "" : "Historial"
            Accessible.name: "Ver historial de exportaciones"
            Layout.alignment: Qt.AlignVCenter
            onClicked: root.historyRequested()
        }

        StyledButton {
            objectName: "aboutButton"
            iconName: "info"
            text: root.width < 950 ? "" : "Acerca de"
            Accessible.name: "Ver información, licencia y componentes de terceros"
            Layout.alignment: Qt.AlignVCenter
            onClicked: root.aboutRequested()
        }

        StyledComboBox {
            objectName: "textScaleSelector"
            displayTextRightPadding: 2
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: 92
            Accessible.name: "Tamaño del texto"
            model: ["100%", "125%", "150%"]
            currentIndex: root.textScale === 1.5 ? 2 : root.textScale === 1.25 ? 1 : 0
            onActivated: index => root.textScaleRequested([1, 1.25, 1.5][index])
        }

        StyledComboBox {
            id: themeModeSelector
            objectName: "themeModeSelector"
            Layout.alignment: Qt.AlignVCenter
            Layout.preferredWidth: root.textScale > 1 ? 145 : root.width < 700 ? 112 : 140
            Accessible.name: "Apariencia de la aplicación"
            model: ["Sistema", "Claro", "Oscuro"]
            iconNames: root.textScale > 1 ? [] : ["brightness_auto", "light_mode", "dark_mode"]
            displayTextRightPadding: root.textScale > 1
                ? 2 : themeModeSelector.indicator.width + themeModeSelector.spacing
            currentIndex: !root.viewModel ? 0
                : root.viewModel.themeMode === "system" ? 0
                : root.viewModel.themeMode === "light" ? 1 : 2
            onActivated: index => {
                if (root.viewModel)
                    root.viewModel.setThemeMode(["system", "light", "dark"][index])
            }
        }
    }
}
