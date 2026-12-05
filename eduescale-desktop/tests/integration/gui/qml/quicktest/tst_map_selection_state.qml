import QtQuick
import QtTest
import EduEscale.Gui.Maps 1.0

TestCase {
    id: testCase
    name: "MapSelectionState"
    when: windowShown

    Component { id: stateComponent; MapSelectionState {} }

    function test_selectionRejectsOtherLevelsAndCopiesCodes() {
        var state = createTemporaryObject(stateComponent, testCase)
        verify(state !== null)
        var codes = ["150101", "150103"]
        compare(state.update("district", codes), true)
        codes.push("150104")
        compare(state.districtCodes, ["150101", "150103"])
        compare(state.update("province", ["1501"]), false)
        compare(state.districtCodes, ["150101", "150103"])
        state.clear()
        compare(state.level, "district")
        compare(state.departmentCodes.length, 0)
        compare(state.provinceCodes.length, 0)
        compare(state.districtCodes.length, 0)
    }
}
