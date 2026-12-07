pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import EduEscale.Gui.Dialogs 1.0

TestCase {
    id: testCase
    name: "ExportHistory"
    when: windowShown
    width: 800
    height: 600

    QtObject {
        id: fakeViewModel
        property var exportHistory: []
        property string exportHistoryWarning: ""
    }
    Component {
        id: dialogComponent
        ExportHistoryDialog { viewModel: fakeViewModel }
    }
    property var dialog

    function init() {
        fakeViewModel.exportHistory = []
        fakeViewModel.exportHistoryWarning = ""
        dialog = createTemporaryObject(dialogComponent, testCase)
        verify(dialog !== null)
        dialog.open()
        tryCompare(dialog, "visible", true)
    }
    function cleanup() { dialog.close() }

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

    function test_entriesWarningAndClose() {
        var list = findChild(dialog, "exportHistoryList")
        var warning = findChild(dialog, "exportHistoryWarning")
        compare(list.count, 0)
        compare(warning.visible, false)
        var empty = findByText(dialog.contentItem, "Todavía no hay exportaciones registradas.")
        verify(empty !== null)
        compare(empty.visible, true)
        fakeViewModel.exportHistory = [
            { format: "Excel", status: "Completada", file: "colegios.xlsx",
              timestamp: "hoy", filters: "Lima" },
            { format: "PDF", status: "Fallida", file: "colegios.pdf",
              timestamp: "ayer", filters: "Todo el Perú" }
        ]
        tryCompare(list, "count", 2)
        compare(empty.visible, false)
        tryVerify(function() { return list.itemAtIndex(0) !== null })
        verify(findByText(list.itemAtIndex(0), "Excel · Completada") !== null)
        verify(findByText(list.itemAtIndex(0), "colegios.xlsx · hoy") !== null)
        verify(findByText(list.itemAtIndex(0), "Lima") !== null)
        fakeViewModel.exportHistoryWarning = "No se pudo guardar el historial"
        compare(warning.visible, true)
        compare(warning.text, fakeViewModel.exportHistoryWarning)
        findChild(dialog, "closeExportHistoryButton").click()
        tryCompare(dialog, "visible", false)
    }
}
