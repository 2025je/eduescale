pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import EduEscale.Gui.Components 1.0
import EduEscale.Gui.Styles 1.0 as EduStyle

Frame {
    id: root
    objectName: "searchesCard"

    required property var viewModel
    required property var searchModel
    required property int windowWidth
    required property int windowHeight
    property bool operationRunning: false
    property string filterNotice: ""
    property string fileNotice: ""

    signal clearSavedSearchesRequested()

    padding: 14

    background: Rectangle {
        radius: EduStyle.Style.cardRadius
        color: EduStyle.Style.surfaceColor
        border.width: 1
        border.color: EduStyle.Style.borderColor
    }

    function portableSearches() {
        var searches = []
        for (let index = 0; index < searchModel.count; index++) {
            let search = searchModel.get(index)
            searches.push({
                name: search.name,
                regionCode: search.regionCode,
                provinceCode: search.provinceCode,
                districtCode: search.districtCode,
                regionLabel: search.regionLabel,
                provinceLabel: search.provinceLabel,
                districtLabel: search.districtLabel,
                management: search.management,
                level: search.level
            })
        }
        return searches
    }

    function mergeImportedSearches(imported) {
        var added = 0
        var duplicates = 0
        for (let index = 0; index < imported.length; index++) {
            let search = imported[index]
            let duplicate = false
            for (let existingIndex = 0; existingIndex < searchModel.count; existingIndex++) {
                if (root.viewModel.savedSearchKey(searchModel.get(existingIndex))
                        === root.viewModel.savedSearchKey(search)) {
                    duplicate = true
                    break
                }
            }
            if (duplicate) {
                duplicates++
                continue
            }
            searchModel.append(search)
            added++
        }
        fileNotice = added
            ? "Se importaron " + added + " búsquedas"
                + (duplicates ? "; " + duplicates + " duplicadas se omitieron." : ".")
            : "No se agregaron búsquedas; todas ya existían."
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 10

        RowLayout {
            Layout.fillWidth: true

            Label {
                Layout.fillWidth: true
                text: "Mis búsquedas"
                color: EduStyle.Style.textColor
                font.pixelSize: EduStyle.Style.sectionTitleFontSize
                font.weight: Font.DemiBold
            }

            StyledButton {
                objectName: "showAllSavedSearchesButton"
                labelObjectName: "searchCountLabel"
                implicitWidth: Math.round(138 * EduStyle.Style.textScale)
                implicitHeight: Math.round(34 * EduStyle.Style.textScale)
                padding: 6
                iconName: "list"
                text: "Ver todas (" + root.searchModel.count + ")"
                font.pixelSize: EduStyle.Style.smallFontSize
                variant: "secondary"
                enabled: root.searchModel.count > 0
                Accessible.name: "Ver todas las búsquedas (" + root.searchModel.count + ")"
                onClicked: allSavedSearchesDialog.open()
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            StyledButton {
                objectName: "importSavedSearchesButton"
                Layout.fillWidth: true
                text: "Importar"
                variant: "secondary"
                Accessible.name: "Importar búsquedas guardadas desde un archivo JSON"
                onClicked: importSavedSearchesDialog.open()
            }

            StyledButton {
                objectName: "exportSavedSearchesButton"
                Layout.fillWidth: true
                text: "Compartir"
                variant: "secondary"
                Accessible.name: "Exportar búsquedas guardadas a un archivo JSON"
                enabled: root.searchModel.count > 0
                onClicked: exportSavedSearchesDialog.open()
            }

            StyledButton {
                objectName: "clearSavedSearchesButton"
                Layout.preferredWidth: 96
                Layout.minimumWidth: 88
                Layout.maximumWidth: 104
                implicitHeight: Math.round(40 * EduStyle.Style.textScale)
                padding: 4
                font.pixelSize: EduStyle.Style.smallFontSize
                iconName: "delete_sweep"
                text: "Limpiar"
                variant: "quiet"
                enabled: root.searchModel.count > 0 && !root.operationRunning
                Accessible.name: "Limpiar todas las búsquedas"
                ToolTip.visible: hovered
                ToolTip.text: Accessible.name
                onClicked: root.clearSavedSearchesRequested()
            }
        }

        Label {
            objectName: "savedSearchesNotice"
            Layout.fillWidth: true
            visible: text.length > 0
            text: root.fileNotice || root.filterNotice
            color: root.fileNotice.length
                ? EduStyle.Style.primaryEmphasisColor
                : EduStyle.Style.mutedTextColor
            wrapMode: Text.WordWrap
            font.pixelSize: EduStyle.Style.smallFontSize
        }

        Item {
            id: searchListViewport
            objectName: "searchListViewport"
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(
                Math.max(searchListView.contentHeight, emptySearchState.implicitHeight),
                Math.max(180, root.windowHeight * 0.45)
            )
            Layout.maximumHeight: Math.max(180, root.windowHeight * 0.45)
            clip: true

            ListView {
                id: searchListView
                objectName: "searchListView"
                anchors.fill: parent
                clip: true
                model: root.searchModel
                spacing: 6

                delegate: Frame {
                    id: searchDelegate
                    required property int index
                    required property string name
                    required property string regionLabel
                    required property string provinceLabel
                    required property string districtLabel
                    required property string districtCode
                    required property string management
                    required property string level
                    width: searchListView.width - searchListVerticalScrollBar.width
                    padding: 12

                    background: Rectangle {
                        radius: EduStyle.Style.controlRadius
                        color: EduStyle.Style.subtleSurfaceColor
                        border.width: 1
                        border.color: EduStyle.Style.borderColor
                    }

                    RowLayout {
                        anchors.fill: parent
                        spacing: 10

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4

                            StyledTextField {
                                objectName: "savedSearchName_" + searchDelegate.index
                                Layout.fillWidth: true
                                text: searchDelegate.name
                                placeholderText: "Nombre de búsqueda"
                                Accessible.name: "Nombre de búsqueda"
                                onEditingFinished: {
                                    var normalizedName = text.trim()
                                    if (normalizedName.length) {
                                        root.searchModel.setProperty(searchDelegate.index, "name", normalizedName)
                                    } else {
                                        text = searchDelegate.name
                                    }
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: {
                                    var location = []
                                    if (searchDelegate.regionLabel)
                                        location.push(searchDelegate.regionLabel)
                                    if (searchDelegate.provinceLabel)
                                        location.push(searchDelegate.provinceLabel)
                                    if (searchDelegate.districtCode)
                                        location.push(searchDelegate.districtLabel)
                                    return location.length
                                        ? location.join(" / ")
                                        : "Todo el Perú"
                                }
                                color: EduStyle.Style.textColor
                                font.weight: Font.DemiBold
                            }

                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: "Gestión: " + searchDelegate.management.replace(/,/g, ", ")
                                    + " · Nivel: " + searchDelegate.level.replace(/,/g, ", ")
                                color: EduStyle.Style.mutedTextColor
                                font.pixelSize: EduStyle.Style.bodyFontSize
                            }
                        }

                        StyledButton {
                            objectName: "removeSavedSearch_" + searchDelegate.index
                            text: "Quitar"
                            variant: "quiet"
                            implicitHeight: Math.round(32 * EduStyle.Style.textScale)
                            font.pixelSize: EduStyle.Style.smallFontSize
                            padding: 4
                            enabled: !root.operationRunning
                            Accessible.name: "Quitar búsqueda " + searchDelegate.name
                            onClicked: root.searchModel.remove(searchDelegate.index)
                        }
                    }
                }

                ScrollBar.vertical: StyledScrollBar {
                    id: searchListVerticalScrollBar
                    objectName: "searchListVerticalScrollBar"
                    anchors.right: parent.right
                    policy: ScrollBar.AsNeeded
                    visible: searchListView.contentHeight
                        > searchListView.height + 1
                    active: visible
                    interactive: true
                    width: EduStyle.Style.scrollBarWidth
                }
            }

            Rectangle {
                id: emptySearchState
                objectName: "emptySearchState"
                anchors.fill: parent
                implicitHeight: emptySearchLabel.implicitHeight + 24
                visible: root.searchModel.count === 0
                radius: EduStyle.Style.controlRadius
                color: EduStyle.Style.subtleSurfaceColor
                border.width: 1
                border.color: EduStyle.Style.borderColor

                Label {
                    id: emptySearchLabel
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.margins: 12
                    text: "Todavía no hay búsquedas. Elige ubicación, gestión y nivel educativo; después agrégala."
                    color: EduStyle.Style.mutedTextColor
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                }
            }
        }
    }

    Dialog {
        id: allSavedSearchesDialog
        objectName: "allSavedSearchesDialog"
        title: "Todas las búsquedas"
        modal: true
        width: Math.min(Math.max(280, root.windowWidth - 32), 760)
        height: Math.min(Math.max(260, root.windowHeight - 96), 720)
        anchors.centerIn: Overlay.overlay
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        padding: 12

        contentItem: ColumnLayout {
            spacing: 10

            ListView {
                id: allSavedSearchesList
                objectName: "allSavedSearchesListView"
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumHeight: 180
                clip: true
                model: root.searchModel
                spacing: 6

                delegate: Frame {
                    id: allSearchesDelegate
                    required property int index
                    required property string name
                    required property string regionLabel
                    required property string provinceLabel
                    required property string districtLabel
                    required property string districtCode
                    required property string management
                    required property string level
                    width: allSavedSearchesList.width
                        - allSavedSearchesScrollBar.width
                    padding: 12

                    background: Rectangle {
                        radius: EduStyle.Style.controlRadius
                        color: EduStyle.Style.subtleSurfaceColor
                        border.width: 1
                        border.color: EduStyle.Style.borderColor
                    }

                    RowLayout {
                        anchors.fill: parent
                        spacing: 10

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 4

                            Label {
                                Layout.fillWidth: true
                                text: allSearchesDelegate.name
                                wrapMode: Text.WordWrap
                                color: EduStyle.Style.textColor
                                font.weight: Font.DemiBold
                            }

                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: {
                                    var location = []
                                    if (allSearchesDelegate.regionLabel)
                                        location.push(allSearchesDelegate.regionLabel)
                                    if (allSearchesDelegate.provinceLabel)
                                        location.push(allSearchesDelegate.provinceLabel)
                                    if (allSearchesDelegate.districtCode)
                                        location.push(allSearchesDelegate.districtLabel)
                                    return location.length
                                        ? location.join(" / ")
                                        : "Todo el Perú"
                                }
                                color: EduStyle.Style.textColor
                                font.weight: Font.DemiBold
                            }

                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: "Gestión: " + allSearchesDelegate.management.replace(/,/g, ", ")
                                    + " · Nivel: " + allSearchesDelegate.level.replace(/,/g, ", ")
                                color: EduStyle.Style.mutedTextColor
                                font.pixelSize: EduStyle.Style.bodyFontSize
                            }
                        }

                        StyledButton {
                            text: "Quitar"
                            variant: "quiet"
                            implicitHeight: Math.round(32 * EduStyle.Style.textScale)
                            font.pixelSize: EduStyle.Style.smallFontSize
                            padding: 4
                            enabled: !root.operationRunning
                            Accessible.name: "Quitar búsqueda " + allSearchesDelegate.name
                            onClicked: root.searchModel.remove(allSearchesDelegate.index)
                        }
                    }
                }

                ScrollBar.vertical: StyledScrollBar {
                    id: allSavedSearchesScrollBar
                    objectName: "allSavedSearchesScrollBar"
                    anchors.right: parent.right
                    policy: ScrollBar.AsNeeded
                    visible: allSavedSearchesList.contentHeight
                        > allSavedSearchesList.height + 1
                    active: visible
                    interactive: true
                    width: EduStyle.Style.scrollBarWidth
                }
            }

            StyledButton {
                objectName: "closeAllSavedSearchesDialogButton"
                Layout.alignment: Qt.AlignRight
                text: "Cerrar"
                variant: "secondary"
                onClicked: allSavedSearchesDialog.close()
            }
        }
    }

    FileDialog {
        id: importSavedSearchesDialog
        objectName: "importSavedSearchesDialog"
        title: "Importar búsquedas"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Búsquedas EduEscale (*.json)"]
        onAccepted: root.viewModel.loadSavedSearches(selectedFile.toString())
    }

    FileDialog {
        id: exportSavedSearchesDialog
        objectName: "exportSavedSearchesDialog"
        title: "Compartir búsquedas"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Búsquedas EduEscale (*.json)"]
        defaultSuffix: "json"
        onAccepted: {
            if (root.viewModel.saveSavedSearches(
                    selectedFile.toString(),
                    root.portableSearches()
                )) {
                root.fileNotice = "Archivo de búsquedas guardado."
            }
        }
    }

    Connections {
        target: root.viewModel

        function onSavedSearchesLoaded(searches) {
            root.mergeImportedSearches(searches)
        }
    }
}
