pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import EduEscale.Gui.Dialogs 1.0

TestCase {
    id: testCase
    name: "ErrorDialog"
    when: windowShown
    width: 800
    height: 600

    Component {
        id: dialogComponent
        ErrorDialog { hostWindow: testCase }
    }

    function findByText(item, text) {
        if (item.text === text)
            return item
        if (!item.children)
            return null
        for (let index = 0; index < item.children.length; index++) {
            let found = findByText(item.children[index], text)
            if (found)
                return found
        }
        return null
    }

    function test_detailsAndClose() {
        var dialog = createTemporaryObject(dialogComponent, testCase)
        verify(dialog !== null)
        dialog.details = "No se pudo completar la operación"
        dialog.open()
        tryCompare(dialog, "visible", true)
        var details = findByText(dialog.contentItem, dialog.details)
        verify(details !== null)
        compare(details.readOnly, true)
        var close = findByText(dialog.contentItem, "Cerrar")
        verify(close !== null)
        close.click()
        tryCompare(dialog, "visible", false)
    }
}
