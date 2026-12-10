import QtQuick
import QtTest

TestCase {
    name: "TravelSuggestions"
    when: windowShown

    property var dialog
    property var model

    function init() {
        schoolWindow.returnToSearchConfiguration()
        schoolWindow.clearLocationSelection()
        dialog = findChild(schoolWindow, "travelDistrictSuggestionsDialog")
        model = schoolWindow.travelDistrictSuggestionModel
        verify(dialog !== null)
    }

    function cleanup() {
        dialog.close()
        schoolWindow.clearLocationSelection()
        model.clear()
    }

    function test_invalidSuggestionsCannotBeApplied() {
        testSetup.showTravelSuggestions(
            [{ code: "150101", latitude: 100, longitude: -77 }])
        tryCompare(schoolWindow, "travelSuggestionsAlert", true)
        schoolWindow.openTravelDistrictSuggestions()
        tryCompare(dialog, "visible", true)
        verify(dialog.errorMessage.indexOf("punto representativo válido") >= 0)
        compare(model.count, 0)
        compare(findChild(dialog, "applyTravelDistrictSuggestionsButton").enabled, false)
    }

    function test_selectSortAndApply() {
        testSetup.showTravelSuggestions([
            { code: "150101", latitude: -12.05, longitude: -77.03 },
            { code: "150103", latitude: -12.05, longitude: -76.9 },
            { code: "150101", latitude: -12.05, longitude: -77.03 }
        ])
        tryCompare(schoolWindow, "travelSuggestionsAlert", true)
        schoolWindow.openTravelDistrictSuggestions()
        tryCompare(dialog, "visible", true)
        compare(model.count, 2)
        compare(dialog.selectedDistrictCount, 2)
        var headerNames = [
            "travelDistrictSortStraightDistance",
            "travelDistrictSortStraightDuration",
            "travelDistrictSortRoadDistance",
            "travelDistrictSortRoadDuration"
        ]
        for (let index = 0; index < headerNames.length; index++) {
            let button = findChild(dialog, headerNames[index])
            verify(button !== null)
            compare(button.contentItem.text, button.text)
        }
        var header = findChild(dialog, "travelDistrictSortStraightDistance")
        header.click()
        compare(schoolWindow.travelDistrictSortKey, "straightDistanceSortValue")
        compare(schoolWindow.travelDistrictSortAscending, true)
        compare(header.contentItem.text, header.text)
        header.click()
        compare(schoolWindow.travelDistrictSortAscending, false)
        var list = findChild(dialog, "travelDistrictSuggestionList")
        tryVerify(function() { return list.itemAtIndex(0) !== null })
        var firstToggle = list.itemAtIndex(0).children[0]
        compare(firstToggle.checked, true)
        firstToggle.click()
        compare(model.get(0).selected, false)
        model.setRoleData(1, "selected", false)
        compare(dialog.selectedDistrictCount, 0)
        var apply = findChild(dialog, "applyTravelDistrictSuggestionsButton")
        compare(apply.enabled, false)
        var selectedCode = model.get(0).code
        firstToggle.click()
        compare(dialog.selectedDistrictCount, 1)
        compare(apply.enabled, true)
        apply.click()
        tryCompare(dialog, "visible", false)
        var selectedCodes = testSetup.selectedDistrictCodes()
        compare(selectedCodes.length, 1)
        compare(selectedCodes[0], selectedCode)
    }
}
