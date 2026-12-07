import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

StyledDialog {
    id: errorDialog
    required property var hostWindow
    property string details: ""
    title: "Error"
    modal: true
    anchors.centerIn: parent
    width: Math.min(hostWindow.width - 40, 760)
    height: Math.min(hostWindow.height - 40, 560)
    standardButtons: Dialog.NoButton
    contentItem: ColumnLayout {
        spacing: 12

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            StyledTextArea {
                text: errorDialog.details
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
            }
        }

        StyledButton {
            Layout.alignment: Qt.AlignRight
            text: "Cerrar"
            variant: "secondary"
            implicitHeight: EduStyle.Style.compactButtonHeight
            font.pixelSize: EduStyle.Style.bodyFontSize
            padding: 6
            onClicked: errorDialog.close()
        }
    }
}
