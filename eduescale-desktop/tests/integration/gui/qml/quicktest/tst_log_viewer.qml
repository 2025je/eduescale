pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import EduEscale.Gui.Dialogs 1.0

TestCase {
    id: testCase
    name: "LogViewer"
    when: windowShown

    QtObject {
        id: fakeViewModel
        property var files: ["actual", "anterior"]
        property string error: ""
        property string content: "registro procesado"
        property string rawContent: "registro original"
        property int pageNumber: 1
        property int pageCount: 3
        readonly property bool canPrevious: pageNumber > 1
        readonly property bool canNext: pageNumber < pageCount
        property int selectedFile: -1
        property string selectedLevel: ""
        function selectFile(index) { selectedFile = index }
        function setLogLevelFilter(level) { selectedLevel = level }
        function configureHighlighting(document, colors, enabled) {}
        function refresh() {}
        function goToPage(page) { pageNumber = page }
        function previousPage() { pageNumber-- }
        function nextPage() { pageNumber++ }
        function clearLogs() { return true }
    }
    Component {
        id: dialogComponent
        LogViewerDialog { viewModel: fakeViewModel }
    }
    property var dialog

    function init() {
        fakeViewModel.pageNumber = 1
        fakeViewModel.selectedFile = -1
        fakeViewModel.selectedLevel = ""
        dialog = createTemporaryObject(dialogComponent, testCase)
        verify(dialog !== null)
        dialog.open()
        tryCompare(dialog, "visible", true)
    }

    function cleanup() { dialog.close() }

    function test_filterRawTextAndPagination() {
        compare(fakeViewModel.selectedFile, 0)
        var files = findChild(dialog, "logFileSelector")
        files.currentIndex = 1
        files.activated(1)
        compare(fakeViewModel.selectedFile, 1)
        var levels = findChild(dialog, "logLevelSelector")
        levels.currentIndex = 4
        levels.activated(4)
        compare(fakeViewModel.selectedLevel, "error")
        var content = findChild(dialog, "logViewerContent")
        compare(content.text, "registro procesado")
        findChild(dialog, "rawLogToggle").click()
        compare(content.text, "registro original")
        var previous = findChild(dialog, "previousLogPageButton")
        var next = findChild(dialog, "nextLogPageButton")
        compare(previous.enabled, false)
        compare(next.enabled, true)
        next.click()
        compare(fakeViewModel.pageNumber, 2)
        compare(previous.enabled, true)
        findChild(dialog, "lastLogPageButton").click()
        compare(fakeViewModel.pageNumber, 3)
        compare(next.enabled, false)
        findChild(dialog, "firstLogPageButton").click()
        compare(fakeViewModel.pageNumber, 1)
    }

    function test_unavailableViewModel() {
        dialog.viewModel = null
        var error = findChild(dialog, "logViewerError")
        compare(error.visible, true)
        verify(error.text.indexOf("no está disponible") >= 0)
        compare(findChild(dialog, "logFileSelector").enabled, false)
        compare(findChild(dialog, "nextLogPageButton").enabled, false)
        compare(findChild(dialog, "clearAllLogsButton").enabled, false)
    }
}
