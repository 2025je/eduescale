pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import EduEscale.Gui.Styles 1.0 as EduStyle

ComboBox {
    id: control

    property var iconNames: []
    property real displayTextRightPadding: control.indicator.width + control.spacing

    implicitHeight: EduStyle.Style.comboHeight
    font.pixelSize: EduStyle.Style.bodyFontSize
    padding: 6
    leftPadding: 9
    rightPadding: 28

    contentItem: RowLayout {
        spacing: 7

        MaterialSymbol {
            symbolName: control.currentIndex >= 0
                && control.currentIndex < control.iconNames.length
                ? control.iconNames[control.currentIndex] : ""
            symbolSize: control.font.pixelSize + 2
            symbolColor: control.enabled
                ? EduStyle.Style.textColor
                : EduStyle.Style.disabledTextColor
            visible: symbolName.length > 0
        }

        Text {
            objectName: control.objectName + "DisplayText"
            Layout.fillWidth: true
            leftPadding: 2
            rightPadding: control.displayTextRightPadding
            text: control.displayText
            font: control.font
            color: control.enabled
                ? EduStyle.Style.textColor
                : EduStyle.Style.disabledTextColor
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }

    background: Rectangle {
        radius: height / 2
        color: !control.enabled
            ? EduStyle.Style.disabledSurfaceColor
            : control.popup.visible
            ? EduStyle.Style.primarySubtleColor
            : EduStyle.Style.subtleSurfaceColor
        border.width: control.activeFocus ? 2 : 1
        border.color: !control.enabled
            ? EduStyle.Style.disabledBorderColor
            : control.activeFocus || control.popup.visible
            ? EduStyle.Style.primaryColor
            : EduStyle.Style.borderColor
    }

    delegate: ItemDelegate {
        id: popupDelegate
        required property int index
        objectName: "comboPopupDelegate"
        width: control.width - EduStyle.Style.comboPopupPadding * 2
        implicitHeight: EduStyle.Style.comboItemHeight
        text: control.textAt(index)
        font: control.font
        highlighted: control.highlightedIndex === index
        hoverEnabled: true

        contentItem: RowLayout {
            spacing: 7

            MaterialSymbol {
                symbolName: popupDelegate.index >= 0 && popupDelegate.index < control.iconNames.length
                    ? control.iconNames[popupDelegate.index] : ""
                symbolSize: popupDelegate.font.pixelSize + 2
                symbolColor: EduStyle.Style.textColor
                visible: symbolName.length > 0
            }

            Text {
                Layout.fillWidth: true
                leftPadding: 2
                rightPadding: 8
                text: popupDelegate.text
                font: popupDelegate.font
                color: EduStyle.Style.textColor
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
            }
        }

        background: Rectangle {
            radius: EduStyle.Style.controlRadius - 2
            color: popupDelegate.highlighted
                ? EduStyle.Style.primarySubtleColor
                : popupDelegate.hovered
                ? EduStyle.Style.subtleSurfaceColor
                : "transparent"
        }
    }

    popup: Popup {
        id: comboPopup
        objectName: control.objectName + "Popup"
        y: control.height - 1
        width: control.width
        padding: EduStyle.Style.comboPopupPadding
        implicitHeight: Math.min(
            listView.contentHeight,
            EduStyle.Style.comboPopupMaxHeight
        ) + topPadding + bottomPadding

        contentItem: ListView {
            id: listView
            clip: true
            implicitHeight: contentHeight
            model: comboPopup.visible ? control.delegateModel : null
            currentIndex: control.highlightedIndex
            ScrollIndicator.vertical: ScrollIndicator {}
        }

        background: Rectangle {
            radius: EduStyle.Style.cardRadius
            color: EduStyle.Style.surfaceColor
            border.width: 1
            border.color: EduStyle.Style.borderColor
        }
    }
}
