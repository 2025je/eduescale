pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Frame {
    id: root
    objectName: "schoolDetailsCard"

    required property var window
    property var schoolDetails: window.selectedSchoolDetails
    readonly property var qrSchoolId: root.schoolDetails.schoolId
    readonly property var navigationLinks: root.qrSchoolId !== undefined
        ? window.viewModel.schoolNavigationLinks(root.schoolDetails) : ({})
    readonly property var navigationQrCodes: qrToggle.checked && root.qrSchoolId !== undefined
        ? window.viewModel.schoolNavigationQrCodes(root.schoolDetails) : ({})
    onQrSchoolIdChanged: qrToggle.checked = false
    property var travelController: null
    property bool travelEnabled: false
    property bool travelHasOrigin: false
    property bool travelStraightEnabled: false
    property bool travelRoadEnabled: false
    signal closeRequested()

    anchors.top: parent.top
    anchors.right: parent.right
    anchors.margins: 12
    width: Math.min(390, parent.width - 24)
    height: Math.min(
        parent.height - 24,
        Math.max(260, schoolDetailsContent.implicitHeight
            + schoolDetailsHeader.implicitHeight + 54)
    )
    visible: root.schoolDetails.schoolId !== undefined
    z: 3
    padding: 12

    function schoolCount(value) {
        return value === null || value === undefined
            ? "No informado" : Number(value).toLocaleString()
    }

    function travelDuration(seconds) {
        var minutes = Math.ceil(Number(seconds) / 60)
        if (minutes < 60)
            return minutes + " min"
        var hours = Math.floor(minutes / 60)
        var remainingMinutes = minutes % 60
        return remainingMinutes
            ? hours + " h " + remainingMinutes + " min"
            : hours + " h"
    }

    function travelMetricText(label, metric) {
        if (!metric || metric.state === "loading")
            return label + ": calculando..."
        if (metric.state === "error")
            return label + ": " + metric.error
        return label + ": " + Number(metric.distanceKm).toFixed(1) + " km · "
            + travelDuration(metric.seconds)
    }

    function schoolManagement(value) {
        if (value === "publica")
            return "Pública"
        if (value === "privada")
            return "Privada"
        return "No informada"
    }

    function schoolLevel(value) {
        if (value === "inicial")
            return "Inicial"
        if (value === "primaria")
            return "Primaria"
        if (value === "secundaria")
            return "Secundaria"
        if (value === "basica_alternativa")
            return "Básica Alternativa"
        if (value === "educacion_especial")
            return "Educación Especial"
        if (value === "superior_pedagogica")
            return "Superior Pedagógica"
        if (value === "superior_artistica")
            return "Superior Artística"
        if (value === "superior_tecnologica")
            return "Superior Tecnológica"
        if (value === "cetpro")
            return "CETPRO"
        return value || "Nivel no informado"
    }

    function schoolSettlementText() {
        var locality = String(root.schoolDetails.localidad || "").trim()
        var populatedCenter = String(
            root.schoolDetails.centroPoblado || ""
        ).trim()
        if (!locality)
            return populatedCenter || "No informada"
        if (!populatedCenter
                || locality.toLocaleLowerCase()
                    === populatedCenter.toLocaleLowerCase())
            return locality
        return locality + " · Centro poblado: " + populatedCenter
    }

    function normalizeSpanishText(value) {
        var text = String(value || "")
        return text
            .replace(/Ma�ana/g, "Mañana")
            .replace(/ma�ana/g, "mañana")
            .replace(/Mañ?ana/g, "Mañana")
            .replace(/mañ?ana/g, "mañana")
            .replace(/Ã¡/g, "á")
            .replace(/Ã©/g, "é")
            .replace(/Ã­/g, "í")
            .replace(/Ã³/g, "ó")
            .replace(/Ãº/g, "ú")
            .replace(/Ã/g, "Á")
            .replace(/Ã‰/g, "É")
            .replace(/Ã/g, "Í")
            .replace(/Ã“/g, "Ó")
            .replace(/Ãš/g, "Ú")
            .replace(/Ã±/g, "ñ")
            .replace(/Ã‘/g, "Ñ")
            .replace(/Â/g, "")
    }

    background: Rectangle {
        radius: root.window.cardRadius
        color: root.window.surfaceColor
        border.color: root.window.borderColor
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 10

        RowLayout {
            id: schoolDetailsHeader
            Layout.fillWidth: true
            spacing: 8

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 4

                    MaterialSymbol {
                        symbolName: "school"
                        symbolColor: root.window.primaryColor
                        symbolSize: root.window.captionFontSize + 3
                    }

                    Label {
                        Layout.fillWidth: true
                        text: "FICHA DEL COLEGIO"
                        color: root.window.primaryColor
                        font.pixelSize: root.window.captionFontSize
                        font.weight: Font.DemiBold
                        font.letterSpacing: 0.8
                    }
                }

                Label {
                    objectName: "schoolDetailsName"
                    Layout.fillWidth: true
                    text: root.normalizeSpanishText(
                        root.schoolDetails.nombre
                        || "Colegio sin nombre"
                    )
                    color: root.window.textColor
                    font.pixelSize: root.window.sectionTitleFontSize
                    font.weight: Font.DemiBold
                    wrapMode: Text.WordWrap
                }
            }

            StyledButton {
                objectName: "closeSchoolDetailsButton"
                iconName: "close"
                text: "Cerrar"
                variant: "secondary"
                implicitHeight: root.window.compactButtonHeight
                font.pixelSize: root.window.smallFontSize
                onClicked: root.closeRequested()
            }
        }

        ScrollView {
            id: schoolDetailsScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth

            ColumnLayout {
                id: schoolDetailsContent
                width: schoolDetailsScroll.availableWidth
                spacing: 12

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    MaterialSymbol {
                        symbolName: "place"
                        symbolColor: root.window.mutedTextColor
                        symbolSize: root.window.bodyFontSize + 2
                        Layout.alignment: Qt.AlignTop
                    }

                    Label {
                        objectName: "schoolDetailsLocation"
                        Layout.fillWidth: true
                        text: [
                            root.schoolDetails.distrito,
                            root.schoolDetails.provincia,
                            root.schoolDetails.departamento
                        ].map(root.normalizeSpanishText).filter(function(value) {
                            return Boolean(value)
                        }).join(" · ") || "Ubicación no informada"
                        color: root.window.mutedTextColor
                        font.pixelSize: root.window.bodyFontSize
                        wrapMode: Text.WordWrap
                    }
                }

                ColumnLayout {
                    objectName: "schoolTravelMetrics"
                    Layout.fillWidth: true
                    spacing: 2
                    visible: root.travelEnabled
                        && root.travelController !== null

                    Label {
                        text: "Distancia y tiempo desde el origen"
                        color: root.window.textColor
                        font.weight: Font.DemiBold
                    }

                    Label {
                        objectName: "schoolTravelMetricsValue"
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        text: {
                            if (!root.travelEnabled || !root.travelController)
                                return ""
                            if (!root.travelHasOrigin)
                                return "Elige un punto de partida en Tiempo de viaje."
                            if (!root.travelStraightEnabled && !root.travelRoadEnabled)
                                return "Selecciona al menos un área en Tiempo de viaje."
                            if (root.travelController.schoolMetricsSchoolId
                                    !== String(root.schoolDetails.schoolId || ""))
                                return "Calculando distancia y tiempo..."
                            if (root.travelController.schoolMetricsError)
                                return root.travelController.schoolMetricsError
                            var metrics = root.travelController.schoolMetrics
                            var lines = []
                            if (root.travelStraightEnabled)
                                lines.push(root.travelMetricText("Línea recta", metrics.straight))
                            if (root.travelRoadEnabled)
                                lines.push(root.travelMetricText("Por carretera", metrics.road))
                            return lines.join("\n")
                        }
                        color: root.window.mutedTextColor
                        font.pixelSize: root.window.bodyFontSize
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Rectangle {
                        radius: height / 2
                        color: root.window.primarySubtleColor
                        implicitWidth: managementChipText.implicitWidth + 20
                        implicitHeight: Math.round(28 * root.window.textScale)

                        RowLayout {
                            anchors.centerIn: parent
                            spacing: 4

                            MaterialSymbol {
                                symbolName: "database"
                                symbolColor: root.window.primaryEmphasisColor
                                symbolSize: root.window.smallFontSize + 2
                            }

                            Label {
                                id: managementChipText
                                text: root.schoolManagement(
                                    root.schoolDetails.gestion
                                )
                                color: root.window.primaryEmphasisColor
                                font.pixelSize: root.window.smallFontSize
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        radius: height / 2
                        color: root.window.subtleSurfaceColor
                        implicitHeight: Math.round(28 * root.window.textScale)

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 10
                            anchors.rightMargin: 10
                            spacing: 4

                            MaterialSymbol {
                                symbolName: "school"
                                symbolColor: root.window.textColor
                                symbolSize: root.window.smallFontSize + 2
                            }

                            Label {
                                id: levelChipText
                                Layout.fillWidth: true
                                text: (
                                    root.schoolDetails.niveles || []
                                ).map(root.schoolLevel).join(" · ")
                                    || "Nivel no informado"
                                color: root.window.textColor
                                font.pixelSize: root.window.smallFontSize
                                verticalAlignment: Text.AlignVCenter
                                elide: Text.ElideRight
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 66
                        radius: root.window.controlRadius
                        color: root.window.subtleSurfaceColor

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 8
                            spacing: 2

                            Label {
                                objectName: "schoolDetailsAlumnos"
                                Layout.fillWidth: true
                                text: root.schoolCount(
                                    root.schoolDetails.alumnos
                                )
                                color: root.window.textColor
                                font.pixelSize: root.window.sectionTitleFontSize
                                font.weight: Font.DemiBold
                            }

                            RowLayout {
                                spacing: 4

                                MaterialSymbol {
                                    symbolName: "groups"
                                    symbolColor: root.window.mutedTextColor
                                    symbolSize: root.window.captionFontSize + 2
                                }

                                Label {
                                    text: "ALUMNOS"
                                    color: root.window.mutedTextColor
                                    font.pixelSize: root.window.captionFontSize
                                }
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 66
                        radius: root.window.controlRadius
                        color: root.window.subtleSurfaceColor

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 8
                            spacing: 2

                            Label {
                                objectName: "schoolDetailsSecciones"
                                Layout.fillWidth: true
                                text: root.schoolCount(
                                    root.schoolDetails.secciones
                                )
                                color: root.window.textColor
                                font.pixelSize: root.window.sectionTitleFontSize
                                font.weight: Font.DemiBold
                            }

                            RowLayout {
                                spacing: 4

                                MaterialSymbol {
                                    symbolName: "view_list"
                                    symbolColor: root.window.mutedTextColor
                                    symbolSize: root.window.captionFontSize + 2
                                }

                                Label {
                                    text: "SECCIONES"
                                    color: root.window.mutedTextColor
                                    font.pixelSize: root.window.captionFontSize
                                }
                            }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        implicitHeight: 66
                        radius: root.window.controlRadius
                        color: root.window.subtleSurfaceColor

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 8
                            spacing: 2

                            Label {
                                Layout.fillWidth: true
                                text: (
                                    root.schoolDetails.turnos || []
                                ).map(root.normalizeSpanishText).join(" · ")
                                    || "No informado"
                                color: root.window.textColor
                                font.pixelSize: root.window.bodyFontSize
                                font.weight: Font.DemiBold
                            }

                            RowLayout {
                                spacing: 4

                                MaterialSymbol {
                                    symbolName: "schedule"
                                    symbolColor: root.window.mutedTextColor
                                    symbolSize: root.window.captionFontSize + 2
                                }

                                Label {
                                    text: "TURNOS"
                                    color: root.window.mutedTextColor
                                    font.pixelSize: root.window.captionFontSize
                                }
                            }
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    height: 1
                    color: root.window.borderColor
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4

                    RowLayout {
                        spacing: 4

                        MaterialSymbol {
                            symbolName: "location_on"
                            symbolColor: root.window.mutedTextColor
                            symbolSize: root.window.captionFontSize + 2
                        }

                        Label {
                            text: "DIRECCIÓN"
                            color: root.window.mutedTextColor
                            font.pixelSize: root.window.captionFontSize
                            font.weight: Font.DemiBold
                            font.letterSpacing: 0.6
                        }
                    }

                    Label {
                        objectName: "schoolDetailsAddress"
                        Layout.fillWidth: true
                        text: root.normalizeSpanishText(
                            root.schoolDetails.direccion
                            || "No informada"
                        )
                        color: root.window.textColor
                        wrapMode: Text.WordWrap
                    }

                    StyledButton {
                        objectName: "copySchoolAddressButton"
                        text: "Copiar dirección"
                        variant: "secondary"
                        visible: !!String(root.schoolDetails.direccion || "").trim()
                        onClicked: root.window.viewModel.copyToClipboard(
                            root.normalizeSpanishText(root.schoolDetails.direccion)
                        )
                    }

                    RowLayout {
                        spacing: 4

                        MaterialSymbol {
                            symbolName: "place"
                            symbolColor: root.window.mutedTextColor
                            symbolSize: root.window.captionFontSize + 2
                        }

                        Label {
                            text: "LOCALIDAD"
                            color: root.window.mutedTextColor
                            font.pixelSize: root.window.captionFontSize
                            font.weight: Font.DemiBold
                            font.letterSpacing: 0.6
                        }
                    }

                    Label {
                        objectName: "schoolDetailsSettlement"
                        Layout.fillWidth: true
                        text: root.normalizeSpanishText(root.schoolSettlementText())
                        color: root.window.textColor
                        wrapMode: Text.WordWrap
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    height: 1
                    color: root.window.borderColor
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    Button {
                        id: qrToggle
                        objectName: "schoolQrToggle"
                        Layout.fillWidth: true
                        checkable: true
                        text: checked ? "Ocultar códigos QR de ubicación"
                                      : "Mostrar códigos QR de ubicación"
                    }

                    Flow {
                        Layout.fillWidth: true
                        visible: qrToggle.checked && !!root.navigationLinks.coordinates
                        spacing: 6
                        StyledButton {
                            objectName: "copySchoolCoordinatesButton"
                            text: "Copiar coordenadas"
                            variant: "secondary"
                            onClicked: root.window.viewModel.copyToClipboard(root.navigationLinks.coordinates)
                        }
                        StyledButton {
                            objectName: "copyGoogleMapsLinkButton"
                            text: "Copiar enlace de Google Maps"
                            variant: "secondary"
                            onClicked: root.window.viewModel.copyToClipboard(root.navigationLinks.googleMaps)
                        }
                        StyledButton {
                            objectName: "copyWazeLinkButton"
                            text: "Copiar enlace de Waze"
                            variant: "secondary"
                            onClicked: root.window.viewModel.copyToClipboard(root.navigationLinks.waze)
                        }
                    }

                    Label {
                        objectName: "schoolQrUnavailable"
                        Layout.fillWidth: true
                        visible: qrToggle.checked && !root.navigationQrCodes.googleMaps
                        text: "No hay coordenadas válidas para generar los códigos QR."
                        color: root.window.mutedTextColor
                        wrapMode: Text.WordWrap
                    }

                    GridLayout {
                        Layout.fillWidth: true
                        visible: !!root.navigationQrCodes.googleMaps
                        columns: root.width >= 345 ? 2 : 1
                        columnSpacing: 8
                        rowSpacing: 8

                        ColumnLayout {
                            Layout.alignment: Qt.AlignHCenter
                            spacing: 4

                            Label {
                                Layout.alignment: Qt.AlignHCenter
                                text: "Google Maps"
                                color: root.window.textColor
                            }

                            Image {
                                objectName: "schoolGoogleMapsQr"
                                Layout.alignment: Qt.AlignHCenter
                                Layout.preferredWidth: 144
                                Layout.preferredHeight: 144
                                source: root.navigationQrCodes.googleMaps || ""
                                fillMode: Image.PreserveAspectFit
                                smooth: false
                                Accessible.name: "Código QR de Google Maps"
                            }
                        }

                        ColumnLayout {
                            Layout.alignment: Qt.AlignHCenter
                            spacing: 4

                            Label {
                                Layout.alignment: Qt.AlignHCenter
                                text: "Waze"
                                color: root.window.textColor
                            }

                            Image {
                                objectName: "schoolWazeQr"
                                Layout.alignment: Qt.AlignHCenter
                                Layout.preferredWidth: 144
                                Layout.preferredHeight: 144
                                source: root.navigationQrCodes.waze || ""
                                fillMode: Image.PreserveAspectFit
                                smooth: false
                                Accessible.name: "Código QR de Waze"
                            }
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    height: 1
                    color: root.window.borderColor
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 4

                        MaterialSymbol {
                            symbolName: "menu_book"
                            symbolColor: root.window.textColor
                            symbolSize: root.window.bodyFontSize + 2
                        }

                        Label {
                            Layout.fillWidth: true
                            text: "OFERTA EDUCATIVA"
                            color: root.window.textColor
                            font.weight: Font.DemiBold
                        }
                    }

                    RowLayout {
                        spacing: 4

                        MaterialSymbol {
                            symbolName: "menu_book"
                            symbolColor: root.window.mutedTextColor
                            symbolSize: root.window.smallFontSize + 2
                        }

                        Label {
                            objectName: "schoolDetailsOfferCount"
                            text: {
                                var count = (
                                    root.schoolDetails.ofertaEducativa || []
                                ).length
                                return count + (count === 1 ? " oferta" : " ofertas")
                            }
                            color: root.window.mutedTextColor
                            font.pixelSize: root.window.smallFontSize
                        }
                    }
                }

                Repeater {
                    objectName: "schoolOfferList"
                    model: (
                        root.schoolDetails.ofertaEducativa || []
                    )

                    delegate: Rectangle {
                        id: offerDelegate
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: 48
                        radius: root.window.controlRadius
                        color: root.window.subtleSurfaceColor

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 10
                            anchors.rightMargin: 10
                            spacing: 8

                            Rectangle {
                                Layout.preferredWidth: 3
                                Layout.fillHeight: true
                                radius: 2
                                color: root.window.primaryColor
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 4

                                    MaterialSymbol {
                                        symbolName: "school"
                                        symbolColor: root.window.textColor
                                        symbolSize: root.window.smallFontSize + 3
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        text: root.normalizeSpanishText(
                                            root.schoolLevel(offerDelegate.modelData.nivel)
                                        )
                                            + (offerDelegate.modelData.turno
                                                ? " · "
                                                  + root.normalizeSpanishText(
                                                      offerDelegate.modelData.turno
                                                  )
                                                : "")
                                        color: root.window.textColor
                                        font.weight: Font.DemiBold
                                    }
                                }

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 4

                                    MaterialSymbol {
                                        symbolName: "groups"
                                        symbolColor: root.window.mutedTextColor
                                        symbolSize: root.window.smallFontSize + 2
                                    }

                                    Label {
                                        Layout.fillWidth: true
                                        text: root.schoolCount(offerDelegate.modelData.alumnos)
                                            + " alumnos · "
                                            + root.schoolCount(offerDelegate.modelData.secciones)
                                            + " secciones"
                                        color: root.window.mutedTextColor
                                        font.pixelSize: root.window.smallFontSize
                                    }
                                }
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    visible: (
                        root.schoolDetails.ofertaEducativa || []
                    ).length === 0
                    spacing: 4

                    MaterialSymbol {
                        symbolName: "info"
                        symbolColor: root.window.mutedTextColor
                        symbolSize: root.window.smallFontSize + 2
                    }

                    Label {
                        Layout.fillWidth: true
                        text: "Oferta educativa no informada."
                        color: root.window.mutedTextColor
                    }
                }
            }
        }
    }
}
