pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import EduEscale.Gui.Panels 1.0

TestCase {
    id: testCase
    name: "SavedSearchImport"
    when: windowShown
    visible: true
    width: 640
    height: 480

    QtObject {
        id: fakeViewModel
        signal savedSearchesLoaded(var searches)

        function savedSearchKey(search) {
            return search.regionCode + "|" + search.management + "|" + search.level
        }
    }
    ListModel { id: searches }
    Component {
        id: panelComponent
        SavedSearchesPanel {
            viewModel: fakeViewModel
            searchModel: searches
            windowWidth: 640
            windowHeight: 480
        }
    }
    property var panel

    function search(name, region) {
        return {
            name: name, regionCode: region, provinceCode: "", districtCode: "",
            regionLabel: region, provinceLabel: "", districtLabel: "",
            management: "publica", level: "primaria"
        }
    }
    function init() {
        searches.clear()
        panel = createTemporaryObject(panelComponent, testCase)
        verify(panel !== null)
    }
    function cleanup() { searches.clear() }

    function test_mergeRejectsExistingAndIncomingDuplicates() {
        searches.append(search("Original", "15"))
        fakeViewModel.savedSearchesLoaded([
            search("Misma búsqueda", "15"),
            search("Nueva", "13"),
            search("Nueva duplicada", "13")
        ])
        compare(searches.count, 2)
        compare(searches.get(0).name, "Original")
        compare(searches.get(1).name, "Nueva")
        verify(panel.fileNotice.indexOf("1 búsquedas") >= 0)
        verify(panel.fileNotice.indexOf("2 duplicadas") >= 0)
        panel.mergeImportedSearches([search("Otra copia", "15")])
        compare(searches.count, 2)
        verify(panel.fileNotice.indexOf("todas ya existían") >= 0)
    }

    function test_portableSearchesPreservesFields() {
        searches.append(search("Lima", "15"))
        var exported = panel.portableSearches()
        compare(exported.length, 1)
        compare(exported[0].name, "Lima")
        compare(exported[0].regionCode, "15")
        compare(exported[0].management, "publica")
        compare(exported[0].level, "primaria")
    }
}
