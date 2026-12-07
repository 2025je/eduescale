import QtQuick
import QtTest
import EduEscale.Gui.Dialogs 1.0

TestCase {
    id: testCase
    name: "ExportConfirmation"
    when: windowShown

    Component {
        id: dialogComponent
        ExportConfirmationDialog {}
    }
    SignalSpy { id: confirmed; signalName: "confirmed" }
    property var dialog

    function init() {
        dialog = createTemporaryObject(dialogComponent, testCase)
        verify(dialog !== null)
        confirmed.target = dialog
        confirmed.clear()
        dialog.open()
        tryCompare(dialog, "visible", true)
    }

    function cleanup() {
        dialog.close()
        confirmed.target = null
    }

    function test_confirmWithMaps() {
        dialog.showGoogleMapsOption = true
        var maps = findChild(dialog, "googleMapsCheckBox")
        compare(maps.visible, true)
        compare(dialog.includeGoogleMaps, false)
        maps.click()
        compare(dialog.includeGoogleMaps, true)
        findChild(dialog, "confirmActionButton").click()
        compare(confirmed.count, 1)
        tryCompare(dialog, "visible", false)
    }

    function test_cancelDoesNotConfirm() {
        compare(findChild(dialog, "googleMapsCheckBox").visible, false)
        findChild(dialog, "cancelConfirmationButton").click()
        tryCompare(dialog, "visible", false)
        compare(confirmed.count, 0)
    }
}
