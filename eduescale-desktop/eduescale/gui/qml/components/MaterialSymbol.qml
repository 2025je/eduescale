import QtQuick

Text {
    property string symbolName: ""
    property color symbolColor: "white"
    property real symbolSize: 20

    function glyphFor(name) {
        switch ((name || "").toLowerCase()) {
        case "history": return "\uE889"
        case "search": return "\uE8B6"
        case "database": return "\uF20E"
        case "link": return "\uE157"
        case "sync": return "\uE627"
        case "add": return "\uE145"
        case "info": return "\uE88E"
        case "hourglass_top": return "\uEA5B"
        case "brightness_auto": return "\uE1AB"
        case "light_mode": return "\uE518"
        case "dark_mode": return "\uE51C"
        case "assignment": return "\uE85D"
        case "cancel": return "\uE5C9"
        case "close": return "\uE5CD"
        case "table_chart": return "\uE265"
        case "picture_as_pdf": return "\uE415"
        case "archive": return "\uE149"
        case "school": return "\uEA19"
        case "groups": return "\uF233"
        case "view_list": return "\uE8EF"
        case "schedule": return "\uE8B5"
        case "location_on": return "\uE0C8"
        case "place": return "\uE55F"
        case "menu_book": return "\uEA19"
        case "tune": return "\uE8EF"
        case "checklist": return "\uE85D"
        case "map": return "\uE55F"
        case "delete": return "\uE872"
        case "undo": return "\uE166"
        case "redo": return "\uE15A"
        case "restart_alt": return "\uF053"
        default: return ""
        }
    }

    text: glyphFor(symbolName)
    textFormat: Text.PlainText
    renderType: Text.NativeRendering
    font.family: "Material Symbols Outlined"
    font.pixelSize: symbolSize
    font.weight: Font.Normal
    font.capitalization: Font.MixedCase
    font.preferShaping: true
    font.features: { "liga": 1, "clig": 1, "dlig": 1 }
    font.letterSpacing: 0
    font.wordSpacing: 0
    color: symbolColor
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
}
