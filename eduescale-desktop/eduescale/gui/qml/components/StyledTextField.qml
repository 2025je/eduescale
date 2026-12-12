import QtQuick
import QtQuick.Controls
import EduEscale.Gui.Styles 1.0 as EduStyle

TextField {
    id: control

    implicitHeight: EduStyle.Style.textInputHeight
    font.pixelSize: EduStyle.Style.bodyFontSize
    color: EduStyle.Style.textColor
    placeholderTextColor: EduStyle.Style.mutedTextColor
    selectionColor: EduStyle.Style.highContrast ? EduStyle.Style.primaryColor : EduStyle.Style.primarySubtleHoverColor
    selectedTextColor: EduStyle.Style.highContrast ? EduStyle.Style.primaryTextColor : EduStyle.Style.textColor
    padding: 8

    background: Rectangle {
        radius: height / 2
        color: control.enabled
            ? EduStyle.Style.subtleSurfaceColor
            : EduStyle.Style.disabledSurfaceColor
        border.width: control.activeFocus ? 2 : 1
        border.color: !control.enabled
            ? EduStyle.Style.disabledBorderColor
            : control.activeFocus
            ? EduStyle.Style.primaryColor
            : EduStyle.Style.borderColor
    }
}
