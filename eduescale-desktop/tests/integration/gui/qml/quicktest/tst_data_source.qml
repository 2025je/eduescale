pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import EduEscale.Gui.Panels 1.0
import EduEscale.Gui.Components 1.0

TestCase {
    id: testCase
    name: "DataSource"
    when: windowShown
    visible: true
    width: 640
    height: 480

    QtObject {
        id: fakeViewModel
        property string dataSource: "online"
        property bool offlineMode: false
        property bool operationRunning: false
        property bool exportRunning: false
        property bool offlineDatabaseAvailable: false
        property string offlineDatabaseUrl: "file:///offline.sqlite3"
        property string offlineDatabaseName: "Base local"
        property string offlineDatabaseStats: "10 colegios"
        property string updatedUrl: ""
        function setDataSource(source) { dataSource = source }
        function updateOfflineDatabase(url) { updatedUrl = url }
    }

    Component {
        id: panelComponent
        DataSourcePanel {
            width: 600
            windowWidth: 640
            workflowStep: WorkflowStepper.Filters
            viewModel: fakeViewModel
        }
    }
    SignalSpy { id: selectRequested; signalName: "selectOfflineDatabaseRequested" }
    SignalSpy { id: saveRequested; signalName: "saveOfflineDatabaseRequested" }
    property var panel

    function init() {
        fakeViewModel.dataSource = "online"
        fakeViewModel.offlineMode = false
        fakeViewModel.operationRunning = false
        fakeViewModel.exportRunning = false
        fakeViewModel.offlineDatabaseAvailable = false
        fakeViewModel.updatedUrl = ""
        panel = createTemporaryObject(panelComponent, testCase)
        verify(panel !== null)
        selectRequested.target = panel
        saveRequested.target = panel
        selectRequested.clear()
        saveRequested.clear()
    }

    function cleanup() {
        selectRequested.target = null
        saveRequested.target = null
    }

    function test_switchAndRequestDatabase() {
        var combo = findChild(panel, "dataSourceCombo")
        var controls = findChild(panel, "offlineDatabaseControls")
        compare(combo.currentIndex, 0)
        compare(controls.visible, false)
        combo.activated(1)
        compare(fakeViewModel.dataSource, "offline")
        compare(combo.currentIndex, 1)
        compare(controls.visible, true)
        findChild(panel, "selectOfflineDatabaseButton").click()
        compare(selectRequested.count, 1)
        findChild(panel, "updateOfflineDatabaseButton").click()
        compare(saveRequested.count, 1)
        fakeViewModel.offlineDatabaseAvailable = true
        findChild(panel, "updateOfflineDatabaseButton").click()
        compare(fakeViewModel.updatedUrl, fakeViewModel.offlineDatabaseUrl)
        compare(saveRequested.count, 1)
        combo.activated(0)
        compare(controls.visible, false)
    }

    function test_busyAndWorkflowDisableControls() {
        fakeViewModel.setDataSource("offline")
        fakeViewModel.operationRunning = true
        compare(findChild(panel, "dataSourceCombo").enabled, false)
        compare(findChild(panel, "selectOfflineDatabaseButton").enabled, false)
        compare(findChild(panel, "updateOfflineDatabaseButton").enabled, false)
        fakeViewModel.operationRunning = false
        fakeViewModel.exportRunning = true
        compare(findChild(panel, "dataSourceCombo").enabled, false)
        compare(findChild(panel, "updateOfflineDatabaseButton").enabled, false)
        panel.workflowStep = WorkflowStepper.Review
        compare(panel.visible, false)
    }

    function test_offlineModeDisablesOnlineControls() {
        fakeViewModel.offlineMode = true
        compare(findChild(panel, "offlineModeLabel").visible, true)
        compare(findChild(panel, "dataSourceCombo").enabled, false)
        fakeViewModel.dataSource = "offline"
        compare(findChild(panel, "updateOfflineDatabaseButton").enabled, false)
    }
}
