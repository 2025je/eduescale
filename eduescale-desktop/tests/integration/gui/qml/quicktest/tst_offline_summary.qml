import QtQuick
import QtTest
import EduEscale.Gui.Dialogs 1.0

TestCase {
    id: testCase
    name: "OfflineSummary"
    when: windowShown

    QtObject {
        id: fakeViewModel
        property var offlineDatabaseLocationSummary: ({
            total_schools: 0, department_count: 0, province_count: 0,
            district_count: 0, locations: []
        })
    }
    Component {
        id: dialogComponent
        OfflineDatabaseSummaryDialog { viewModel: fakeViewModel }
    }
    property var dialog

    function init() {
        fakeViewModel.offlineDatabaseLocationSummary = {
            total_schools: 0, department_count: 0, province_count: 0,
            district_count: 0, locations: []
        }
        dialog = createTemporaryObject(dialogComponent, testCase)
        verify(dialog !== null)
        dialog.open()
        tryCompare(dialog, "visible", true)
    }

    function cleanup() { dialog.close() }

    function test_emptyAndPopulatedLocations() {
        var list = findChild(dialog, "offlineDatabaseLocationList")
        compare(list.visible, false)
        compare(list.count, 0)
        fakeViewModel.offlineDatabaseLocationSummary = {
            total_schools: 3, department_count: 1, province_count: 1,
            district_count: 2,
            locations: [
                { region: "Lima", province: "Lima", district: "Lima", schools: 2 },
                { region: "Lima", province: "Lima", district: "Lince", schools: 1 }
            ]
        }
        compare(list.visible, true)
        tryCompare(list, "count", 2)
        findChild(dialog, "closeOfflineDatabaseSummaryButton").click()
        tryCompare(dialog, "visible", false)
    }
}
