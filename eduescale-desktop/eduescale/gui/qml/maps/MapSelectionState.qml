import QtQuick

QtObject {
    property string level: "district"
    property var departmentCodes: []
    property var provinceCodes: []
    property var districtCodes: []

    function update(selectionLevel, codes) {
        if (selectionLevel !== "district")
            return false
        departmentCodes = []
        provinceCodes = []
        districtCodes = codes.slice()
        return true
    }

    function clear() {
        level = "district"
        departmentCodes = []
        provinceCodes = []
        districtCodes = []
    }
}
