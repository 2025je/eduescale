pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import EduEscale.Gui.Dialogs 1.0

TestCase {
    id: testCase
    name: "About"
    when: windowShown

    QtObject {
        id: fakeUpdates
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
        property var updates: fakeUpdates
        property var aboutInfo: ({
            application: { name: "EduEscale", version: "1.0", license: "MIT",
                copyright: "Copyright", licenseText: "Texto de licencia" },
            components: [{ name: "Qt", version: "6", direct: true,
                license: "LGPL", category: "Interfaz" }],
            geographicSources: {
                districts: { provider: "INEI", url: "https://example.test/distritos",
                    version: "2023", source_date: null, generated_at: null,
                    derived_boundaries: [] },
                plazas: { provider: "OpenStreetMap", url: "https://example.test/plazas",
                    version: null, source_date: null, generated_at: null }
            }
        })
    }
    Component {
        id: dialogComponent
        AboutDialog { viewModel: fakeViewModel }
    }
    property var dialog

    function init() {
        fakeUpdates.busy = false
        fakeUpdates.available = false
        fakeUpdates.checks = 0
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

    function test_licenseViewResetsOnClose() {
        var list = findChild(dialog, "aboutComponentList")
        var license = findChild(dialog, "aboutLicenseText")
        compare(list.visible, true)
        compare(list.count, 1)
        tryVerify(function() { return list.itemAtIndex(0) !== null })
        verify(findByText(list.itemAtIndex(0), "Qt") !== null)
        verify(findByText(list.itemAtIndex(0), "v6") !== null)
        verify(findByText(list.itemAtIndex(0), "Directa") !== null)
        verify(findByText(list.itemAtIndex(0), "LGPL") !== null)
        compare(license.visible, false)
        findChild(dialog, "aboutLicenseButton").click()
        compare(dialog.section, "license")
        compare(list.visible, false)
        compare(license.visible, true)
        compare(license.text, "Texto de licencia")
        findChild(dialog, "closeAboutButton").click()
        tryCompare(dialog, "visible", false)
        compare(dialog.section, "components")
        dialog.open()
        tryCompare(dialog, "visible", true)
        compare(list.visible, true)
        findChild(dialog, "aboutGeographicButton").click()
        compare(dialog.section, "geographic")
        var geographic = findChild(dialog, "aboutGeographicText")
        verify(geographic.visible)
        verify(geographic.text.indexOf("INEI") >= 0)
        verify(geographic.text.indexOf("OpenStreetMap") >= 0)
    }

    function test_updateControlsFollowState() {
        var check = findChild(dialog, "checkDesktopUpdatesButton")
        var open = findChild(dialog, "openDesktopUpdateButton")
        compare(open.visible, false)
        check.click()
        compare(fakeUpdates.checks, 1)
        fakeUpdates.busy = true
        compare(check.enabled, false)
        fakeUpdates.available = true
        compare(open.visible, true)
    }
}
