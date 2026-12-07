pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import EduEscale.Gui.Components 1.0

TestCase {
    id: testCase
    name: "SearchActionBar"
    when: windowShown
    visible: true
    width: 640
    height: 480

    QtObject {
        id: fakeViewModel
        property bool operationRunning: false
        property bool exportRunning: false
        property bool cancelRequested: false
        property bool offlineDatabaseAvailable: false
        property bool progressVisible: false
        property bool progressIndeterminate: false
        property real progressMaximum: 100
        property real progressValue: 0
        property string progressMessage: ""
        property string statusText: ""
        property string dataSource: "online"
        property int cancelCalls: 0
        function cancelOperation() { cancelCalls++ }
    }
    Component {
        id: barComponent
        SearchActionBar { width: 600; windowWidth: 640; searchCount: 0; viewModel: fakeViewModel }
    }
    SignalSpy { id: requested; signalName: "searchRequested" }
    property var bar

    function init() {
        fakeViewModel.operationRunning = false
        fakeViewModel.exportRunning = false
        fakeViewModel.cancelRequested = false
        fakeViewModel.offlineDatabaseAvailable = false
        fakeViewModel.progressVisible = false
        fakeViewModel.dataSource = "online"
        fakeViewModel.cancelCalls = 0
        bar = createTemporaryObject(barComponent, testCase)
        verify(bar !== null)
        requested.target = bar
        requested.clear()
    }
    function cleanup() { requested.target = null }

    function test_reviewAvailabilityAndSignal() {
        var review = findChild(bar, "scrapeButton")
        compare(review.enabled, false)
        bar.searchCount = 1
        compare(review.enabled, true)
        review.click()
        compare(requested.count, 1)
        fakeViewModel.dataSource = "offline"
        compare(review.enabled, false)
        fakeViewModel.offlineDatabaseAvailable = true
        compare(review.enabled, true)
        fakeViewModel.exportRunning = true
        compare(review.enabled, false)
    }

    function test_progressAndCancellation() {
        fakeViewModel.operationRunning = true
        fakeViewModel.progressVisible = true
        fakeViewModel.progressValue = 30
        fakeViewModel.progressMessage = "30 de 100"
        var progress = findChild(bar, "progressIndicator")
        var cancel = findChild(bar, "cancelScrapeButton")
        compare(progress.visible, true)
        compare(progress.value, 30)
        compare(findChild(bar, "statusLabel").text, "30 de 100")
        compare(cancel.visible, true)
        cancel.click()
        compare(fakeViewModel.cancelCalls, 1)
        fakeViewModel.cancelRequested = true
        compare(cancel.enabled, false)
    }
}
