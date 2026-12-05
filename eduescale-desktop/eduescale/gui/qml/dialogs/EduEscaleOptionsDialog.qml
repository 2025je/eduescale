import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

StyledDialog {
    id: eduEscaleOptionsDialog
    objectName: "eduEscaleOptionsDialog"
    property string outputUrl: ""
    property string validationMessage: ""
    property alias compressed: compressEduEscaleCheckBox.checked
    property alias protectedFile: protectEduEscaleCheckBox.checked
    required property var viewModel
    signal optionsAccepted(string outputUrl, string password, bool protectedFile, bool compressed)
    title: "Opciones del archivo .eduescale"
    modal: true
    anchors.centerIn: parent
    width: Math.min(parent.width - 40, 440)
    standardButtons: Dialog.NoButton
    onClosed: {
        eduEscalePasswordField.clear();
        eduEscalePasswordConfirmationField.clear();
        validationMessage = "";
    }

    contentItem: ColumnLayout {
        spacing: 10

        Label {
            objectName: "eduEscaleVersionInfo"
            Layout.fillWidth: true
            text: "Versión del formato: " + eduEscaleOptionsDialog.viewModel.eduEscaleFormatVersion + "\nVersión de EduEscale Desktop: " + eduEscaleOptionsDialog.viewModel.eduEscaleApplicationVersion
            wrapMode: Text.Wrap
        }

        StyledCheckBox {
            id: compressEduEscaleCheckBox
            objectName: "compressEduEscaleCheckBox"
            Layout.fillWidth: true
            text: "Comprimir el archivo (no cifra su contenido)"
            enabled: !protectEduEscaleCheckBox.checked
        }

        StyledCheckBox {
            id: protectEduEscaleCheckBox
            objectName: "protectEduEscaleCheckBox"
            Layout.fillWidth: true
            text: "Proteger con contraseña"
            onToggled: eduEscaleOptionsDialog.validationMessage = ""
        }

        StyledTextField {
            id: eduEscalePasswordField
            objectName: "eduEscalePasswordField"
            Layout.fillWidth: true
            visible: protectEduEscaleCheckBox.checked
            enabled: visible
            echoMode: TextInput.Password
            placeholderText: "Contraseña (mínimo 8 caracteres)"
        }

        StyledTextField {
            id: eduEscalePasswordConfirmationField
            objectName: "eduEscalePasswordConfirmationField"
            Layout.fillWidth: true
            visible: protectEduEscaleCheckBox.checked
            enabled: visible
            echoMode: TextInput.Password
            placeholderText: "Confirmar contraseña"
        }

        Label {
            Layout.fillWidth: true
            visible: eduEscaleOptionsDialog.validationMessage.length > 0
            text: eduEscaleOptionsDialog.validationMessage
            color: EduStyle.Style.dangerColor
            wrapMode: Text.Wrap
        }

        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8

            StyledButton {
                objectName: "cancelEduEscaleOptionsButton"
                text: "Cancelar"
                variant: "secondary"
                onClicked: eduEscaleOptionsDialog.close()
            }

            StyledButton {
                objectName: "confirmEduEscaleOptionsButton"
                text: "Exportar"
                variant: "primary"
                onClicked: {
                    if (protectEduEscaleCheckBox.checked) {
                        if (eduEscalePasswordField.text.length < 8) {
                            eduEscaleOptionsDialog.validationMessage = "La contraseña debe tener al menos 8 caracteres.";
                            return;
                        }
                        if (eduEscalePasswordField.text !== eduEscalePasswordConfirmationField.text) {
                            eduEscaleOptionsDialog.validationMessage = "Las contraseñas no coinciden.";
                            return;
                        }
                    }
                    eduEscaleOptionsDialog.optionsAccepted(
                        eduEscaleOptionsDialog.outputUrl,
                        protectEduEscaleCheckBox.checked
                            ? eduEscalePasswordField.text : "",
                        protectEduEscaleCheckBox.checked,
                        !protectEduEscaleCheckBox.checked
                            && compressEduEscaleCheckBox.checked
                    )
                    eduEscaleOptionsDialog.close();
                }
            }
        }
    }
}
