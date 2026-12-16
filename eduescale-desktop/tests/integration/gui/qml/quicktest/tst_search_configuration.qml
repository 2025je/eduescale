import QtQuick
import QtTest
import EduEscale.Gui.Components 1.0

TestCase {
    name: "SearchConfiguration"
    when: windowShown

    property var searches
    property var publicManagement
    property var privateManagement
    property var primaryLevel
    property var addButton
    property var reviewButton

    function init() {
        schoolWindow.returnToSearchConfiguration()
        schoolWindow.clearLocationSelection()
        findChild(schoolWindow, "locationTabs").currentIndex = 0
        searches = findChild(schoolWindow, "filterSetsModel")
        verify(searches !== null)
        searches.clear()
        publicManagement = findChild(schoolWindow, "publicManagement")
        privateManagement = findChild(schoolWindow, "privateManagement")
        primaryLevel = findChild(schoolWindow, "primaryLevel")
        addButton = findChild(schoolWindow, "addFilterSetButton")
        reviewButton = findChild(schoolWindow, "scrapeButton")
        findChild(schoolWindow, "clearCriteriaSelectionButton").click()
    }

    function cleanup() {
        findChild(schoolWindow, "allSavedSearchesDialog").close()
        schoolWindow.returnToSearchConfiguration()
        schoolWindow.clearLocationSelection()
        searches.clear()
        findChild(schoolWindow, "clearCriteriaSelectionButton").click()
    }

    function selectCriteria() {
        publicManagement.checked = true
        primaryLevel.checked = true
    }

    function selectLimaDistrict() {
        findChild(schoolWindow, "locationTabs").currentIndex = 1
        var department = findChild(schoolWindow, "departmentCombo")
        var province = findChild(schoolWindow, "provinceCombo")
        var district = findChild(schoolWindow, "districtCombo")
        tryVerify(function() { return department.indexOfValue("15") >= 0 })
        department.currentIndex = department.indexOfValue("15")
        department.activated(department.currentIndex)
        tryVerify(function() { return province.indexOfValue("1501") >= 0 })
        province.currentIndex = province.indexOfValue("1501")
        province.activated(province.currentIndex)
        tryVerify(function() { return district.indexOfValue("150101") >= 0 })
        district.currentIndex = district.indexOfValue("150101")
    }

    function test_criteriaRequiredAndClearDoesNotRemoveSearches() {
        compare(addButton.enabled, false)
        compare(reviewButton.enabled, false)
        publicManagement.checked = true
        compare(addButton.enabled, false)
        primaryLevel.checked = true
        compare(addButton.enabled, true)
        addButton.click()
        compare(searches.count, 1)
        compare(reviewButton.enabled, true)

        findChild(schoolWindow, "clearCriteriaSelectionButton").click()
        compare(publicManagement.checked, false)
        compare(primaryLevel.checked, false)
        compare(addButton.enabled, false)
        compare(searches.count, 1)
        compare(reviewButton.enabled, true)
    }

    function test_duplicateSearchIsRejected() {
        selectCriteria()
        addButton.click()
        addButton.click()
        compare(searches.count, 1)
        verify(schoolWindow.filterNotice.indexOf("ya está en Mis búsquedas") >= 0)

        privateManagement.checked = true
        addButton.click()
        compare(searches.count, 2)
        compare(schoolWindow.filterNotice, "")
    }

    function test_reviewAndReturnPreserveSearch() {
        selectCriteria()
        addButton.click()
        reviewButton.click()
        compare(schoolWindow.workflowStep, WorkflowStepper.Review)
        var reviewPage = findChild(schoolWindow, "schoolWizardReviewPage")
        tryCompare(reviewPage, "visible", true)
        var summary = findChild(schoolWindow, "searchReviewSummary").text
        verify(summary.indexOf("Todo el Perú") >= 0)
        verify(summary.indexOf("primaria") >= 0)

        findChild(schoolWindow, "backToSearchButton").click()
        compare(schoolWindow.workflowStep, WorkflowStepper.Filters)
        compare(searches.count, 1)
        compare(reviewButton.enabled, true)
    }

    function test_changingDepartmentClearsDependentSelections() {
        selectLimaDistrict()
        var department = findChild(schoolWindow, "departmentCombo")
        var province = findChild(schoolWindow, "provinceCombo")
        var district = findChild(schoolWindow, "districtCombo")
        compare(district.currentValue, "150101")

        department.currentIndex = department.indexOfValue("13")
        department.activated(department.currentIndex)
        tryVerify(function() { return province.indexOfValue("1301") >= 0 })
        compare(province.currentValue, "")
        compare(district.currentValue, "")
        compare(district.enabled, false)
    }

    function test_switchingLocationTabsUsesActiveSelection() {
        selectCriteria()
        selectLimaDistrict()
        addButton.click()
        compare(searches.count, 1)
        verify(schoolWindow.currentSearchSummary().indexOf("LIMA / LIMA / LIMA") >= 0)

        var tabs = findChild(schoolWindow, "locationTabs")
        tabs.currentIndex = 0
        addButton.click()
        compare(searches.count, 2)
        verify(schoolWindow.currentSearchSummary().indexOf("Todo el Perú") >= 0)

        tabs.currentIndex = 1
        addButton.click()
        compare(searches.count, 2)
        verify(schoolWindow.filterNotice.indexOf("ya está en Mis búsquedas") >= 0)
    }

    function test_clearLocationResetsCombosButKeepsSearches() {
        selectCriteria()
        selectLimaDistrict()
        addButton.click()
        schoolWindow.clearLocationSelection()
        compare(findChild(schoolWindow, "departmentCombo").currentValue, "")
        compare(findChild(schoolWindow, "provinceCombo").currentValue, "")
        compare(findChild(schoolWindow, "districtCombo").currentValue, "")
        compare(findChild(schoolWindow, "districtCombo").enabled, false)
        compare(searches.count, 1)
        verify(schoolWindow.currentSearchSummary().indexOf("LIMA / LIMA / LIMA") >= 0)
    }

    function test_invalidMapLevelDoesNotChangeSearches() {
        selectCriteria()
        addButton.click()
        schoolWindow.updateMapSelection("province", null)
        compare(schoolWindow.filterNotice, "El mapa solo permite seleccionar distritos.")
        compare(searches.count, 1)
        schoolWindow.clearMapSelection()
        compare(schoolWindow.filterNotice, "")
        compare(searches.count, 1)
    }

    function test_renameSearchTrimsAndRejectsEmptyName() {
        selectCriteria()
        addButton.click()
        var list = findChild(schoolWindow, "searchListView")
        tryVerify(function() { return list.itemAtIndex(0) !== null })
        var nameField = findChild(list.itemAtIndex(0), "savedSearchName_0")
        verify(nameField !== null)
        nameField.text = "  Lima escolar  "
        nameField.editingFinished()
        verify(schoolWindow.currentSearchSummary().indexOf("Lima escolar:") === 0)
        nameField.text = "   "
        nameField.editingFinished()
        compare(nameField.text, "Lima escolar")
        verify(schoolWindow.currentSearchSummary().indexOf("Lima escolar:") === 0)
    }

    function test_removeAndClearSavedSearches() {
        var clearButton = findChild(schoolWindow, "clearSavedSearchesButton")
        var showAllButton = findChild(schoolWindow, "showAllSavedSearchesButton")
        var exportButton = findChild(schoolWindow, "exportSavedSearchesButton")
        compare(clearButton.enabled, false)
        compare(showAllButton.enabled, false)
        compare(exportButton.enabled, false)

        selectCriteria()
        addButton.click()
        privateManagement.checked = true
        addButton.click()
        compare(searches.count, 2)
        var list = findChild(schoolWindow, "searchListView")
        tryVerify(function() { return list.itemAtIndex(0) !== null })
        var removeButton = findChild(list.itemAtIndex(0), "removeSavedSearch_0")
        verify(removeButton !== null)
        removeButton.click()
        compare(searches.count, 1)
        compare(clearButton.enabled, true)
        compare(showAllButton.enabled, true)
        compare(exportButton.enabled, true)

        clearButton.click()
        compare(searches.count, 0)
        compare(clearButton.enabled, false)
        compare(showAllButton.enabled, false)
        compare(exportButton.enabled, false)
        tryCompare(findChild(schoolWindow, "emptySearchState"), "visible", true)
        compare(reviewButton.enabled, false)
    }

    function test_showAllDialogOpensAndCloses() {
        selectCriteria()
        addButton.click()
        var dialog = findChild(schoolWindow, "allSavedSearchesDialog")
        findChild(schoolWindow, "showAllSavedSearchesButton").click()
        tryCompare(dialog, "visible", true)
        compare(findChild(schoolWindow, "allSavedSearchesListView").count, 1)
        findChild(schoolWindow, "closeAllSavedSearchesDialogButton").click()
        tryCompare(dialog, "visible", false)
        compare(searches.count, 1)
    }
}
