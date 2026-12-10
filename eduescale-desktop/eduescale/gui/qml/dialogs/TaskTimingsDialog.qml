import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

StyledDialog {
    id: root
    objectName: "taskTimingsDialog"
    required property var viewModel
    readonly property bool available: !!viewModel
    title: "Tiempos de tareas"
    modal: true
    anchors.centerIn: parent
    width: Math.min(parent.width - 40, 820)
    height: Math.min(parent.height - 40, 600)
    standardButtons: Dialog.NoButton
    onOpened: if (available) viewModel.refresh()

    Timer {
        interval: 2000
        running: root.visible && root.available
        repeat: true
        onTriggered: root.viewModel.refresh()
    }

    contentItem: ColumnLayout {
        spacing: 10
        Label {
            Layout.fillWidth: true
            text: "Últimas 500 tareas terminadas. Las fechas con zona horaria se muestran en hora local; los tiempos se guardan en los registros de diagnóstico."
            color: EduStyle.Style.mutedTextColor
            wrapMode: Text.WordWrap
        }
        Label {
            objectName: "taskTimingsError"
            Layout.fillWidth: true
            visible: !root.available || root.viewModel.error.length > 0
            text: root.available ? root.viewModel.error : "Los tiempos no están disponibles."
            color: EduStyle.Style.dangerColor
            wrapMode: Text.WordWrap
        }
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            clip: true
            StyledTextArea {
                objectName: "taskTimingsContent"
                text: root.available ? root.viewModel.content : ""
                placeholderText: "Todavía no hay tareas registradas."
                readOnly: true
                selectByMouse: true
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            StyledButton {
                objectName: "closeTaskTimingsButton"
                text: "Cerrar"
                Accessible.name: "Cerrar tiempos de tareas"
                onClicked: root.close()
            }
        }
    }
}
