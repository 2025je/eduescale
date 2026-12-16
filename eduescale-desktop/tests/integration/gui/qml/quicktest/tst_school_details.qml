import QtQuick
import QtTest
import EduEscale.Gui.Components 1.0

TestCase {
    name: "SchoolDetails"
    when: windowShown

    property var card
    property var qrToggle

    function init() {
        schoolWindow.workflowStep = WorkflowStepper.Searching
        verify(testSetup.selectSchool({
            schoolId: "school",
            nombre: "Colegio Ejemplo",
            direccion: "Av. Principal",
            latitud: -12.1,
            longitud: -77.2
        }))
        card = findChild(schoolWindow, "schoolDetailsCard")
        verify(card !== null)
        tryCompare(card, "visible", true)
        qrToggle = findChild(card, "schoolQrToggle")
        verify(qrToggle !== null)
    }

    function cleanup() {
        verify(testSetup.selectSchool({}))
    }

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

    function test_schoolOfferDelegateDisplaysModelData() {
        verify(testSetup.selectSchool({
            schoolId: "offer",
            ofertaEducativa: [{
                nivel: "primaria", turno: "Mañana", alumnos: 42, secciones: 3
            }]
        }))
        var offers = findChild(card, "schoolOfferList")
        tryCompare(offers, "count", 1)
        tryVerify(function() { return offers.itemAt(0) !== null })
        verify(findByText(offers.itemAt(0), "Primaria · Mañana") !== null)
        verify(findByText(offers.itemAt(0), "42 alumnos · 3 secciones") !== null)
    }

    function test_qrCollapsedAndResetsForAnotherSchool() {
        compare(qrToggle.checked, false)
        qrToggle.click()
        compare(qrToggle.checked, true)
        verify(testSetup.selectSchool({
            schoolId: "another",
            nombre: "Otro colegio",
            latitud: -3.7,
            longitud: -73.2
        }))
        compare(qrToggle.checked, false)
    }

    function test_copyAddressAndNavigation() {
        findChild(card, "copySchoolAddressButton").click()
        compare(testSetup.clipboardText(), "Av. Principal")
        qrToggle.click()
        findChild(card, "copySchoolCoordinatesButton").click()
        compare(testSetup.clipboardText(), "-12.1, -77.2")
        findChild(card, "copyGoogleMapsLinkButton").click()
        compare(testSetup.clipboardText(), "https://www.google.com/maps/search/?api=1&query=-12.1,-77.2")
        findChild(card, "copyWazeLinkButton").click()
        compare(testSetup.clipboardText(), "https://waze.com/ul?ll=-12.1,-77.2&navigate=yes")
    }

    function test_missingCoordinates() {
        verify(testSetup.selectSchool({
            schoolId: "missing",
            nombre: "Sin coordenadas"
        }))
        qrToggle.click()
        tryCompare(findChild(card, "schoolQrUnavailable"), "visible", true)
        compare(findChild(card, "copySchoolCoordinatesButton").visible, false)
        compare(findChild(card, "copyGoogleMapsLinkButton").visible, false)
        compare(findChild(card, "copyWazeLinkButton").visible, false)
    }

    function test_missingAddressCannotBeCopied() {
        verify(testSetup.selectSchool({
            schoolId: "no-address",
            nombre: "Sin dirección",
            direccion: "  "
        }))
        compare(findChild(card, "copySchoolAddressButton").visible, false)
    }

    function test_settlement_data() {
        return [
            { tag: "missing", localidad: "", centro: "", expected: "No informada" },
            { tag: "center only", localidad: "", centro: "Centro", expected: "Centro" },
            { tag: "same name", localidad: "Lima", centro: "lima", expected: "Lima" },
            { tag: "different names", localidad: "Lima", centro: "Centro",
              expected: "Lima · Centro poblado: Centro" }
        ]
    }

    function test_settlement(data) {
        verify(testSetup.selectSchool({
            schoolId: "settlement",
            localidad: data.localidad,
            centroPoblado: data.centro
        }))
        compare(findChild(card, "schoolDetailsSettlement").text, data.expected)
    }

    function test_closeAndReopenResetsQr() {
        qrToggle.click()
        compare(qrToggle.checked, true)
        findChild(card, "closeSchoolDetailsButton").click()
        tryCompare(card, "visible", false)
        verify(testSetup.selectSchool({
            schoolId: "school",
            latitud: -12.1,
            longitud: -77.2
        }))
        tryCompare(card, "visible", true)
        compare(qrToggle.checked, false)
    }

    function test_zeroCoordinatesAreValid() {
        verify(testSetup.selectSchool({
            schoolId: "zero",
            latitud: 0,
            longitud: 0
        }))
        qrToggle.click()
        compare(findChild(card, "copySchoolCoordinatesButton").visible, true)
        findChild(card, "copySchoolCoordinatesButton").click()
        compare(testSetup.clipboardText(), "0, 0")
    }
}
