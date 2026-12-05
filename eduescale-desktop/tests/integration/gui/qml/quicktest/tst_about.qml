import QtQuick
import QtTest
import EduEscale.Gui.Dialogs 1.0

TestCase {
    id: testCase
    name: "About"
    when: windowShown

    QtObject {
        id: updates
        property bool busy: false
        property bool available: false
        property string status: ""
        property string notes: ""
        property int checks: 0
        function check() { checks++ }
        function openRelease() {}
    }
    QtObject {
        id: fakeViewModel
        property var updates: updates
        property var aboutInfo: ({
            application: { name: "EduEscale", version: "1.0", license: "MIT",
                copyright: "Copyright", licenseText: "Texto de licencia" },
            components: [{ name: "Qt", version: "6", direct: true,
                license: "LGPL", category: "Interfaz" }]
        })
    }
    Component {
        id: dialogComponent
        AboutDialog { viewModel: fakeViewModel }
    }
    property var dialog

    function init() {
        updates.busy = false
        updates.available = false
        updates.checks = 0
        dialog = createTemporaryObject(dialogComponent, testCase)
        verify(dialog !== null)
        dialog.open()
        tryCompare(dialog, "visible", true)
    }

    function cleanup() { dialog.close() }

    function test_licenseViewResetsOnClose() {
        var list = findChild(dialog, "aboutComponentList")
        var license = findChild(dialog, "aboutLicenseText")
        compare(list.visible, true)
        compare(list.count, 1)
        compare(license.visible, false)
        findChild(dialog, "aboutLicenseButton").click()
        compare(dialog.showLicense, true)
        compare(list.visible, false)
        compare(license.visible, true)
        compare(license.text, "Texto de licencia")
        findChild(dialog, "closeAboutButton").click()
        tryCompare(dialog, "visible", false)
        compare(dialog.showLicense, false)
        dialog.open()
        tryCompare(dialog, "visible", true)
        compare(list.visible, true)
    }

    function test_updateControlsFollowState() {
        var check = findChild(dialog, "checkDesktopUpdatesButton")
        var open = findChild(dialog, "openDesktopUpdateButton")
        compare(open.visible, false)
        check.click()
        compare(updates.checks, 1)
        updates.busy = true
        compare(check.enabled, false)
        updates.available = true
        compare(open.visible, true)
    }
}
