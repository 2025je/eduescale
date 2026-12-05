pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import EduEscale.Gui.Dialogs 1.0

TestCase {
    id: testCase
    name: "ExportOptions"
    when: windowShown

    QtObject {
        id: fakeViewModel
        property string eduEscaleFormatVersion: "1"
        property string eduEscaleApplicationVersion: "1.0"
    }

    Component {
        id: dialogComponent
        EduEscaleOptionsDialog { viewModel: fakeViewModel }
    }

    SignalSpy {
        id: accepted
        signalName: "optionsAccepted"
    }

    property var dialog

    function init() {
        dialog = createTemporaryObject(dialogComponent, testCase)
        verify(dialog !== null)
        dialog.outputUrl = "file:///test.eduescale"
        accepted.target = dialog
        accepted.clear()
        dialog.open()
        tryCompare(dialog, "visible", true)
    }

    function cleanup() {
        dialog.close()
        accepted.target = null
    }

    function test_passwordValidationAndCleanup() {
        var protect = findChild(dialog, "protectEduEscaleCheckBox")
        var compress = findChild(dialog, "compressEduEscaleCheckBox")
        var password = findChild(dialog, "eduEscalePasswordField")
        var confirmation = findChild(dialog, "eduEscalePasswordConfirmationField")
        protect.click()
        compare(compress.enabled, false)
        password.text = "corta"
        findChild(dialog, "confirmEduEscaleOptionsButton").click()
        verify(dialog.validationMessage.indexOf("8 caracteres") >= 0)
        compare(accepted.count, 0)
        password.text = "clave-segura"
        confirmation.text = "diferente"
        findChild(dialog, "confirmEduEscaleOptionsButton").click()
        verify(dialog.validationMessage.indexOf("no coinciden") >= 0)
        compare(accepted.count, 0)
        confirmation.text = "clave-segura"
        findChild(dialog, "confirmEduEscaleOptionsButton").click()
        compare(accepted.count, 1)
        compare(Array.prototype.slice.call(accepted.signalArguments[0]), ["file:///test.eduescale", "clave-segura", true, false])
        tryCompare(dialog, "visible", false)
        compare(password.text, "")
        compare(confirmation.text, "")
        compare(dialog.validationMessage, "")
    }

    function test_compressionAndCancel() {
        findChild(dialog, "compressEduEscaleCheckBox").click()
        findChild(dialog, "confirmEduEscaleOptionsButton").click()
        compare(accepted.count, 1)
        compare(Array.prototype.slice.call(accepted.signalArguments[0]), ["file:///test.eduescale", "", false, true])
        dialog.open()
        tryCompare(dialog, "visible", true)
        findChild(dialog, "cancelEduEscaleOptionsButton").click()
        tryCompare(dialog, "visible", false)
        compare(accepted.count, 1)
    }
}
