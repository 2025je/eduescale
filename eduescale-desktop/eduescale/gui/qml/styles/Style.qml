pragma Singleton

import QtQuick

QtObject {
    property bool darkTheme: false
    property bool highContrast: false
    property real textScale: 1
    property SystemPalette systemPalette: SystemPalette { colorGroup: SystemPalette.Active }
    property SystemPalette disabledPalette: SystemPalette { colorGroup: SystemPalette.Disabled }

    readonly property color canvasColor: highContrast ? systemPalette.window : darkTheme ? "#101111" : "#F2F5F3"
    readonly property color surfaceColor: highContrast ? systemPalette.window : darkTheme ? "#1B1D1C" : "#FFFEFC"
    readonly property color subtleSurfaceColor: highContrast ? systemPalette.window : darkTheme ? "#292C2A" : "#F1F4F1"
    readonly property color tabTrackColor: highContrast ? systemPalette.window : darkTheme ? "#252826" : "#E8EDE9"
    readonly property color disabledSurfaceColor: highContrast ? systemPalette.window : darkTheme ? "#303431" : "#E7ECE8"
    readonly property color disabledBorderColor: highContrast ? disabledPalette.windowText : darkTheme ? "#4A504C" : "#C8D0CA"
    readonly property color disabledTextColor: highContrast ? disabledPalette.windowText : darkTheme ? "#AAB2AC" : "#68736C"
    readonly property color primaryColor: highContrast ? systemPalette.highlight : darkTheme ? "#78D9B2" : "#176B50"
    readonly property color primaryTextColor: highContrast ? systemPalette.highlightedText : surfaceColor
    readonly property color primaryHoverColor: highContrast ? systemPalette.highlight : darkTheme ? "#94E4C2" : "#125C45"
    readonly property color primaryActiveColor: highContrast ? systemPalette.highlight : darkTheme ? "#B1EBD0" : "#0C4C39"
    readonly property color primarySubtleColor: highContrast ? systemPalette.window : darkTheme ? "#233A30" : "#B7EBD2"
    readonly property color primarySubtleHoverColor: highContrast ? systemPalette.window : darkTheme ? "#2D493B" : "#A3DDBE"
    readonly property color primaryBorderColor: highContrast ? systemPalette.windowText : darkTheme ? "#476C58" : "#74B99A"
    readonly property color primaryEmphasisColor: highContrast ? systemPalette.windowText : darkTheme ? "#B9EBD0" : "#002114"
    readonly property color borderColor: highContrast ? systemPalette.windowText : darkTheme ? "#383D3A" : "#E1E7E2"
    readonly property color textColor: highContrast ? systemPalette.windowText : darkTheme ? "#F0F2F0" : "#1A1C1A"
    readonly property color mutedTextColor: highContrast ? systemPalette.windowText : darkTheme ? "#BFC7C1" : "#414A44"
    readonly property color dangerColor: highContrast ? systemPalette.windowText : darkTheme ? "#FF8A80" : "#B42318"
    readonly property color dangerSurfaceColor: highContrast ? systemPalette.window : darkTheme ? "#442622" : "#FCE8E6"
    readonly property color dangerHoverColor: highContrast ? systemPalette.window : darkTheme ? "#59332D" : "#FFF4F2"
    readonly property color dangerBorderColor: highContrast ? systemPalette.windowText : darkTheme ? "#805047" : "#E6B8B3"
    readonly property color logTimestampColor: mutedTextColor
    readonly property color logSourceColor: highContrast ? textColor : darkTheme ? "#9CD1B6" : "#1C6A48"
    readonly property color logDebugColor: highContrast ? textColor : darkTheme ? "#BDC3CF" : "#555E6D"
    readonly property color logInfoColor: highContrast ? textColor : darkTheme ? "#6CCAE6" : "#00617D"
    readonly property color logWarningColor: highContrast ? textColor : darkTheme ? "#F2C46D" : "#805000"
    readonly property color logErrorColor: dangerColor
    readonly property color logCriticalColor: highContrast ? textColor : darkTheme ? "#FF91C4" : "#A51651"
    readonly property color logDetailColor: highContrast ? textColor : darkTheme ? "#A3C9FF" : "#005EAA"

    readonly property int appTitleFontSize: Math.round(24 * textScale)
    readonly property int sectionTitleFontSize: Math.round(19 * textScale)
    readonly property int bodyFontSize: Math.round(14 * textScale)
    readonly property int smallFontSize: Math.round(12 * textScale)
    readonly property int captionFontSize: Math.round(11 * textScale)
    readonly property int cardRadius: 16
    readonly property int controlRadius: 12
    readonly property int comboHeight: Math.round(44 * textScale)
    readonly property int comboItemHeight: Math.round(44 * textScale)
    readonly property int comboPopupPadding: 4
    readonly property int comboPopupMaxHeight: 320
    readonly property int checkBoxIndicatorSize: 20
    readonly property int textInputHeight: Math.round(44 * textScale)
    readonly property int progressTrackHeight: 4
    readonly property int tabButtonHeight: Math.round(44 * textScale)
    readonly property int tabIndicatorHeight: 3
    readonly property int tabIndicatorInset: 12
    readonly property int scrollBarWidth: 12
    readonly property int scrollBarThumbWidth: 8
    readonly property int dialogPadding: 20
    readonly property int compactButtonHeight: Math.round(40 * textScale)
    readonly property int actionButtonHeight: Math.round(48 * textScale)
    readonly property int mapStyleSelectorWidth: 148
    readonly property int mapStyleSelectorHeight: 40
}
