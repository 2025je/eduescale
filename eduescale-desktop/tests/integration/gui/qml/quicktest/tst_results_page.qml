import QtQuick
import QtTest
import EduEscale.Gui.Components 1.0

TestCase {
    name: "ResultsPage"
    when: windowShown

    property var page

    function init() {
        schoolWindow.workflowStep = WorkflowStepper.Searching
        schoolWindow.schoolWizardState = "starting"
        page = findChild(schoolWindow, "schoolWizardPage")
        verify(page !== null)
        tryCompare(page, "visible", true)
    }

    function cleanup() {
        page.showTable = false
        schoolWindow.returnToSearchConfiguration()
    }

    function test_switchBetweenMapAndTable() {
        var table = findChild(page, "schoolTablePanel")
        compare(page.showTable, false)
        compare(table.visible, false)
        findChild(page, "schoolViewTableButton").click()
        compare(page.showTable, true)
        compare(table.visible, true)
        findChild(page, "schoolViewMapButton").click()
        compare(page.showTable, false)
        compare(table.visible, false)
    }

    function test_runningAndCancelledStatus() {
        var title = findChild(page, "schoolWizardTitle")
        var status = findChild(page, "schoolWizardStatusLabel")
        verify(title.text.indexOf("Paso 4") >= 0)
        verify(status.text.indexOf("Preparando") >= 0)
        schoolWindow.schoolWizardState = "cancelled"
        schoolWindow.workflowStep = WorkflowStepper.Results
        verify(title.text.indexOf("Paso 4") >= 0)
        verify(status.text.indexOf("cancelada") >= 0)
        compare(findChild(page, "schoolWizardProgress").visible, false)
    }
}
