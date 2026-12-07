pragma Singleton

import QtQuick

QtObject {
    property bool darkTheme: false

    readonly property color canvasColor: darkTheme ? "#101111" : "#F2F5F3"
    readonly property color surfaceColor: darkTheme ? "#1B1D1C" : "#FFFEFC"
    readonly property color subtleSurfaceColor: darkTheme ? "#292C2A" : "#F1F4F1"
    readonly property color tabTrackColor: darkTheme ? "#252826" : "#E8EDE9"
    readonly property color disabledSurfaceColor: darkTheme ? "#303431" : "#E7ECE8"
    readonly property color disabledBorderColor: darkTheme ? "#4A504C" : "#C8D0CA"
    readonly property color disabledTextColor: darkTheme ? "#AAB2AC" : "#68736C"
    readonly property color primaryColor: darkTheme ? "#78D9B2" : "#176B50"
    readonly property color primaryHoverColor: darkTheme ? "#94E4C2" : "#125C45"
    readonly property color primaryActiveColor: darkTheme ? "#B1EBD0" : "#0C4C39"
    readonly property color primarySubtleColor: darkTheme ? "#233A30" : "#B7EBD2"
    readonly property color primarySubtleHoverColor: darkTheme ? "#2D493B" : "#A3DDBE"
    readonly property color primaryBorderColor: darkTheme ? "#476C58" : "#74B99A"
    readonly property color primaryEmphasisColor: darkTheme ? "#B9EBD0" : "#002114"
    readonly property color borderColor: darkTheme ? "#383D3A" : "#E1E7E2"
    readonly property color textColor: darkTheme ? "#F0F2F0" : "#1A1C1A"
    readonly property color mutedTextColor: darkTheme ? "#BFC7C1" : "#414A44"
    readonly property color dangerColor: darkTheme ? "#FF8A80" : "#B42318"
    readonly property color dangerSurfaceColor: darkTheme ? "#442622" : "#FCE8E6"
    readonly property color dangerHoverColor: darkTheme ? "#59332D" : "#FFF4F2"
    readonly property color dangerBorderColor: darkTheme ? "#805047" : "#E6B8B3"
    readonly property color logTimestampColor: mutedTextColor
    readonly property color logSourceColor: darkTheme ? "#9CD1B6" : "#1C6A48"
    readonly property color logDebugColor: darkTheme ? "#BDC3CF" : "#555E6D"
    readonly property color logInfoColor: darkTheme ? "#6CCAE6" : "#00617D"
    readonly property color logWarningColor: darkTheme ? "#F2C46D" : "#805000"
    readonly property color logErrorColor: dangerColor
    readonly property color logCriticalColor: darkTheme ? "#FF91C4" : "#A51651"
    readonly property color logDetailColor: darkTheme ? "#A3C9FF" : "#005EAA"

    readonly property int appTitleFontSize: 24
    readonly property int sectionTitleFontSize: 19
    readonly property int bodyFontSize: 14
    readonly property int smallFontSize: 12
    readonly property int captionFontSize: 11
    readonly property int cardRadius: 16
    readonly property int controlRadius: 12
    readonly property int comboHeight: 44
    readonly property int comboItemHeight: 44
    readonly property int comboPopupPadding: 4
    readonly property int comboPopupMaxHeight: 320
    readonly property int checkBoxIndicatorSize: 20
    readonly property int textInputHeight: 44
    readonly property int progressTrackHeight: 4
    readonly property int tabButtonHeight: 44
    readonly property int tabIndicatorHeight: 3
    readonly property int tabIndicatorInset: 12
    readonly property int scrollBarWidth: 12
    readonly property int scrollBarThumbWidth: 8
    readonly property int dialogPadding: 20
    readonly property int compactButtonHeight: 40
    readonly property int actionButtonHeight: 48
    readonly property int mapStyleSelectorWidth: 148
    readonly property int mapStyleSelectorHeight: 40
}
