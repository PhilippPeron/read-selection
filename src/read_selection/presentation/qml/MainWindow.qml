import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtQuick.Window

ApplicationWindow {
    id: root
    objectName: "mainWindow"

    title: { var _ = translatorVm.language; return translatorVm.translate("app.title") }
    minimumWidth: 900
    minimumHeight: 640
    width: 1000
    height: 700
    visible: !overlayVm.hasTray || overlayVm.mainWindowVisible

    onClosing: (close) => {
        if (overlayVm.hasTray) {
            close.accepted = false
            root.hide()
            overlayVm.setMainWindowVisible(false)
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: themeVm.spacingXl
        spacing: themeVm.spacingLg

        RowLayout {
            Layout.fillWidth: true
            spacing: themeVm.spacingMd

            Text {
                text: { var _ = translatorVm.language; return translatorVm.translate("app.title") }
                font.pixelSize: themeVm.typoSectionTitle
                font.weight: Font.DemiBold
                color: themeVm.colorTextPrimaryLight
            }

            Item { Layout.fillWidth: true }

            Text {
                text: { var _ = translatorVm.language; return translatorVm.translate("settings.language") + ":" }
                color: themeVm.colorTextSecondaryLight
                font.pixelSize: themeVm.typoCaption
                verticalAlignment: Text.AlignVCenter
            }
            ComboBox {
                id: langCombo
                model: ["EN", "DE"]
                currentIndex: translatorVm.language === "de" ? 1 : 0
                onActivated: translatorVm.setLanguage(currentIndex === 1 ? "de" : "en")
                Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("settings.language") }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 300
            color: themeVm.colorSurfaceLight
            border.color: themeVm.colorBorderLight
            border.width: 1
            radius: themeVm.radiusCard

            ScrollView {
                anchors.fill: parent
                anchors.margins: themeVm.spacingMd

                TextArea {
                    id: textInput
                    objectName: "textInput"
                    width: parent.width
                    wrapMode: Text.WordWrap
                    placeholderText: {
                        var _ = translatorVm.language
                        return translatorVm.translate("main.text_placeholder")
                    }
                    font.pixelSize: themeVm.typoBody
                    background: null
                    onTextChanged: playerVm.loadText(text)
                    Accessible.name: {
                        var _ = translatorVm.language
                        return translatorVm.translate("main.text_placeholder")
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: providerContent.implicitHeight + themeVm.spacingMd * 2
            color: themeVm.colorSurfaceLight
            border.color: themeVm.colorBorderLight
            border.width: 1
            radius: themeVm.radiusCard

            ColumnLayout {
                id: providerContent
                anchors.fill: parent
                anchors.margins: themeVm.spacingMd
                spacing: themeVm.spacingMd

                RowLayout {
                    Layout.fillWidth: true

                    Text {
                        text: { var _ = translatorVm.language; return translatorVm.translate("provider.title") }
                        font.pixelSize: themeVm.typoPlayerStatus
                        font.weight: Font.DemiBold
                        color: themeVm.colorTextPrimaryLight
                    }

                    Item { Layout.fillWidth: true }

                    Text {
                        text: {
                            var _ = translatorVm.language
                            return translatorVm.translate("provider.state." + playerVm.providerState)
                        }
                        color: themeVm.colorTextSecondaryLight
                        font.pixelSize: themeVm.typoCaption
                    }
                }

                Text {
                    Layout.fillWidth: true
                    text: playerVm.providerStatusText
                    color: playerVm.providerState === "error" ? themeVm.colorErrorLight : themeVm.colorTextSecondaryLight
                    wrapMode: Text.WordWrap
                    font.pixelSize: themeVm.typoCaption
                }

                ProgressBar {
                    Layout.fillWidth: true
                    visible: playerVm.providerProgressVisible
                    from: 0
                    to: 1
                    value: playerVm.providerProgressVisible ? playerVm.providerProgress : 0
                    Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("provider.download_progress") }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: themeVm.spacingSm

                    Button {
                        visible: playerVm.providerState === "setup_required"
                        text: { var _ = translatorVm.language; return translatorVm.translate("provider.download") }
                        onClicked: playerVm.startProviderSetup()
                        Accessible.name: text
                    }
                    Button {
                        visible: playerVm.providerState === "downloading" || playerVm.providerState === "validating"
                        text: { var _ = translatorVm.language; return translatorVm.translate("provider.cancel_download") }
                        onClicked: playerVm.cancelProviderSetup()
                        Accessible.name: text
                    }
                    Button {
                        visible: playerVm.providerState === "repair_required" || playerVm.providerState === "error"
                        text: { var _ = translatorVm.language; return translatorVm.translate("provider.repair") }
                        onClicked: playerVm.repairProviderAssets()
                        Accessible.name: text
                    }
                    Button {
                        visible: playerVm.providerState === "repair_required" || playerVm.providerState === "error"
                        text: { var _ = translatorVm.language; return translatorVm.translate("provider.retry") }
                        onClicked: playerVm.startProviderSetup()
                        Accessible.name: text
                    }
                    Button {
                        visible: playerVm.providerState === "ready" || playerVm.providerState === "repair_required"
                        text: { var _ = translatorVm.language; return translatorVm.translate("provider.remove") }
                        onClicked: playerVm.removeProviderAssets()
                        Accessible.name: text
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: themeVm.spacingMd

                    Text {
                        text: {
                            var _ = translatorVm.language
                            return translatorVm.translate("provider.local_size") + ": " + playerVm.providerLocalSizeText
                        }
                        color: themeVm.colorTextSecondaryLight
                        font.pixelSize: themeVm.typoCaption
                    }
                    Text {
                        text: {
                            var _ = translatorVm.language
                            return translatorVm.translate("provider.download_size") + ": " + playerVm.providerDownloadSizeText
                        }
                        color: themeVm.colorTextSecondaryLight
                        font.pixelSize: themeVm.typoCaption
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: themeVm.spacingMd

                    Text {
                        text: { var _ = translatorVm.language; return translatorVm.translate("provider.voice") + ":" }
                        color: themeVm.colorTextSecondaryLight
                        font.pixelSize: themeVm.typoCaption
                    }
                    ComboBox {
                        Layout.preferredWidth: 180
                        model: playerVm.voiceOptions
                        currentIndex: playerVm.selectedVoiceIndex
                        onActivated: playerVm.selectVoiceIndex(currentIndex)
                        Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("provider.voice") }
                    }
                    Text {
                        text: { var _ = translatorVm.language; return translatorVm.translate("provider.quality") + ":" }
                        color: themeVm.colorTextSecondaryLight
                        font.pixelSize: themeVm.typoCaption
                    }
                    ComboBox {
                        Layout.preferredWidth: 160
                        model: playerVm.qualityOptions
                        currentIndex: playerVm.selectedQualityIndex
                        onActivated: playerVm.selectQualityIndex(currentIndex)
                        Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("provider.quality") }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: themeVm.spacingSm

                    Button {
                        text: { var _ = translatorVm.language; return translatorVm.translate("provider.import_voice") }
                        onClicked: customVoiceDialog.open()
                        Accessible.name: text
                    }
                }
            }
        }

        FileDialog {
            id: customVoiceDialog
            title: { var _ = translatorVm.language; return translatorVm.translate("provider.choose_voice") }
            fileMode: FileDialog.OpenFile
            nameFilters: ["Voice Builder JSON (*.json)"]
            onAccepted: playerVm.importCustomVoiceFromPath(selectedFile.toString())
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: themeVm.spacingMd

            Button {
                text: { var _ = translatorVm.language; return translatorVm.translate("player.read") }
                enabled: textInput.text.length > 0 && playerVm.canPlay
                onClicked: playerVm.play()
                palette.buttonText: themeVm.colorSurfaceElevatedLight
                Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("player.read") }
                background: Rectangle {
                    color: parent.enabled ? themeVm.colorAccentLight : themeVm.colorTextSecondaryLight
                    radius: themeVm.radiusControl
                }
            }

            Button {
                text: { var _ = translatorVm.language; return translatorVm.translate("player.pause") }
                enabled: playerVm.canPause
                onClicked: playerVm.pause()
                Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("player.pause") }
            }

            Button {
                text: { var _ = translatorVm.language; return translatorVm.translate("player.stop") }
                enabled: playerVm.canStop
                onClicked: playerVm.stop()
                Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("player.stop") }
            }

            Text {
                text: {
                    var _ = translatorVm.language
                    return translatorVm.translate("player.state." + playerVm.state)
                }
                color: themeVm.colorTextSecondaryLight
                font.pixelSize: themeVm.typoPlayerStatus
            }

            Item { Layout.fillWidth: true }

            Button {
                text: "◀"
                enabled: playerVm.canPrev
                onClicked: playerVm.previousSentence()
                ToolTip.visible: hovered
                ToolTip.text: { var _ = translatorVm.language; return translatorVm.translate("player.previous") }
                Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("player.previous") }
            }
            Button {
                text: "▶|"
                enabled: playerVm.canNext
                onClicked: playerVm.nextSentence()
                ToolTip.visible: hovered
                ToolTip.text: { var _ = translatorVm.language; return translatorVm.translate("player.next") }
                Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("player.next") }
            }

            Button {
                id: speedBtn
                property var speedSteps: [0.7, 0.75, 1.0, 1.25, 1.5, 2.0]
                text: playerVm.speed.toFixed(1) + "x"
                ToolTip.visible: hovered
                ToolTip.text: { var _ = translatorVm.language; return translatorVm.translate("player.speed") }
                Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("player.speed") }
                onClicked: {
                    var idx = speedSteps.indexOf(playerVm.speed)
                    playerVm.setSpeed(speedSteps[(idx + 1) % speedSteps.length])
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 60
            color: themeVm.colorSelectionHighlightLight
            border.color: themeVm.colorAccentLight
            border.width: 1
            radius: themeVm.radiusCard
            visible: playerVm.sentenceCount > 0

            Text {
                anchors.fill: parent
                anchors.margins: themeVm.spacingMd
                text: playerVm.currentSentenceText
                color: themeVm.colorTextPrimaryLight
                font.pixelSize: themeVm.typoBody
                wrapMode: Text.WordWrap
                elide: Text.ElideRight
            }
        }

        Text {
            text: playerVm.sentenceCount > 0
                ? (playerVm.currentSentenceIndex + 1) + " / " + playerVm.sentenceCount
                : ""
            color: themeVm.colorTextSecondaryLight
            font.pixelSize: themeVm.typoCaption
        }

        RowLayout {
            spacing: themeVm.spacingSm
            Text {
                text: { var _ = translatorVm.language; return translatorVm.translate("overlay.compact") + " / " + translatorVm.translate("overlay.expand") + " / " + translatorVm.translate("overlay.icon") + ":" }
                color: themeVm.colorTextSecondaryLight
                font.pixelSize: themeVm.typoCaption
            }
            RadioButton {
                text: { var _ = translatorVm.language; return translatorVm.translate("overlay.compact") }
                checked: overlayVm.displayMode === "compact"
                onClicked: overlayVm.setDisplayMode("compact")
            }
            RadioButton {
                text: { var _ = translatorVm.language; return translatorVm.translate("overlay.expand") }
                checked: overlayVm.displayMode === "expanded"
                onClicked: overlayVm.setDisplayMode("expanded")
            }
            RadioButton {
                text: { var _ = translatorVm.language; return translatorVm.translate("overlay.icon") }
                checked: overlayVm.displayMode === "icon"
                onClicked: overlayVm.setDisplayMode("icon")
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: themeVm.spacingSm

            Text {
                text: { var _ = translatorVm.language; return translatorVm.translate("settings.hotkey") + ":" }
                color: themeVm.colorTextSecondaryLight
                font.pixelSize: themeVm.typoCaption
                verticalAlignment: Text.AlignVCenter
            }
            TextField {
                id: hotkeyField
                objectName: "hotkeyField"
                text: hotkeyVm.hotkeyText
                Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("settings.hotkey") }
            }
            Button {
                objectName: "hotkeyApplyButton"
                text: { var _ = translatorVm.language; return translatorVm.translate("settings.hotkey.apply") }
                onClicked: hotkeyVm.apply(hotkeyField.text)
                Accessible.name: { var _ = translatorVm.language; return translatorVm.translate("settings.hotkey.apply") }
            }
            Text {
                objectName: "hotkeyStatusText"
                visible: hotkeyVm.statusMessageKey !== ""
                text: { var _ = translatorVm.language; return translatorVm.translate(hotkeyVm.statusMessageKey) }
                color: themeVm.colorTextSecondaryLight
                font.pixelSize: themeVm.typoCaption
            }
        }

        Rectangle {
            objectName: "largeSelectionBanner"
            Layout.fillWidth: true
            Layout.preferredHeight: largeSelectionRow.implicitHeight + themeVm.spacingMd * 2
            visible: captureFlow.largeSelectionCount > 0
            color: themeVm.colorWarningLight
            radius: themeVm.radiusCard

            RowLayout {
                id: largeSelectionRow
                anchors.fill: parent
                anchors.margins: themeVm.spacingMd
                spacing: themeVm.spacingMd

                Text {
                    Layout.fillWidth: true
                    text: {
                        var _ = translatorVm.language
                        return translatorVm.translate("capture.large.message")
                    }
                    color: themeVm.colorTextPrimaryLight
                    font.pixelSize: themeVm.typoCaption
                    wrapMode: Text.WordWrap
                }
                Button {
                    objectName: "largeSelectionTruncateButton"
                    text: { var _ = translatorVm.language; return translatorVm.translate("capture.large.truncate") }
                    onClicked: captureFlow.confirmTruncate()
                }
                Button {
                    objectName: "largeSelectionCancelButton"
                    text: { var _ = translatorVm.language; return translatorVm.translate("capture.large.cancel") }
                    onClicked: captureFlow.cancelPending()
                }
            }
        }

        Text {
            objectName: "captureErrorText"
            visible: captureFlow.errorMessageKey !== ""
            text: { var _ = translatorVm.language; return translatorVm.translate(captureFlow.errorMessageKey) }
            color: themeVm.colorErrorLight
            font.pixelSize: themeVm.typoCaption
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        Text {
            visible: playerVm.errorMessage !== ""
            text: playerVm.errorMessage
            color: themeVm.colorErrorLight
            font.pixelSize: themeVm.typoCaption
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        Item { Layout.fillHeight: true }
    }
}
