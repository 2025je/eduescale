import QtQuick

QtObject {
    property string level: "department"
    property var departmentCodes: []
    property var provinceCodes: []
    property var districtCodes: []

    function advance() {
        if (level === "department" && departmentCodes.length) {
            level = "province"
            return true
        }
        if (level === "province" && provinceCodes.length) {
            level = "district"
            return true
        }
        return false
    }

    function goBack() {
        if (level === "district")
            level = "province"
        else if (level === "province")
            level = "department"
    }

    function update(selectionLevel, codes) {
        if (selectionLevel !== level)
            return false
        if (selectionLevel === "department") {
            departmentCodes = codes.slice()
            provinceCodes = []
            districtCodes = []
        } else if (selectionLevel === "province") {
            provinceCodes = codes.slice()
            districtCodes = []
        } else {
            districtCodes = codes.slice()
        }
        return true
    }

    function clear() {
        level = "department"
        departmentCodes = []
        provinceCodes = []
        districtCodes = []
    }
}
