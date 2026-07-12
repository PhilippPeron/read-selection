import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Window {
    id: root
    objectName: "overlayWindow"

    property int cornerRadius: overlayVm.displayMode === "icon"
                               ? themeVm.radiusIcon : themeVm.radiusForeground

    width: overlayVm.displayMode === "icon" ? themeVm.sizeIcon
          : (overlayVm.displayMode === "expanded" ? themeVm.sizeExpandedWidth
                                                   : themeVm.sizeCompactWidth)
    height: overlayVm.displayMode === "icon" ? themeVm.sizeIcon
          : (overlayVm.displayMode === "expanded" ? themeVm.sizeExpandedHeight
                                                   : themeVm.sizeCompactHeight)

    color: "transparent"
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
    visible: overlayVm.overlayVisible
    title: { var _ = translatorVm.language; return translatorVm.translate("app.title") }

    Behavior on width {
        NumberAnimation {
            duration: themeVm.reducedMotion ? 0 : themeVm.motionMsTransition
            easing.type: Easing.OutCubic
        }
    }
    Behavior on height {
        NumberAnimation {
            duration: themeVm.reducedMotion ? 0 : themeVm.motionMsTransition
            easing.type: Easing.OutCubic
        }
    }

    component OverlayButton: Rectangle {
        id: btn
        required property string label
        property bool isAccent: false
        property bool active: true
        property string toolTipText: ""
        signal clicked()

        implicitWidth: themeVm.sizePointerTarget
        implicitHeight: themeVm.sizePointerTarget
        radius: themeVm.radiusControl
        color: mouseArea.containsMouse ? (isAccent ? themeVm.colorAccentHoverDark : themeVm.colorOverlayHighlightDark)
             : (isAccent ? themeVm.colorAccentDark : "transparent")
        opacity: active ? 1.0 : 0.4
        activeFocusOnTab: active
        border.width: activeFocus ? 2 : 0
        border.color: themeVm.colorSpeakingDark
        Accessible.role: Accessible.Button
        Accessible.name: toolTipText

        Keys.onPressed: (event) => {
            if (active && (event.key === Qt.Key_Space || event.key === Qt.Key_Return)) {
                clicked()
                event.accepted = true
            }
        }

        Text {
            anchors.centerIn: parent
            text: btn.label
            color: themeVm.colorTextPrimaryDark
            font.pixelSize: themeVm.typoPlayerStatus
            font.weight: Font.DemiBold
        }

        MouseArea {
            id: mouseArea
            anchors.fill: parent
            hoverEnabled: true
            enabled: btn.active
            onClicked: btn.clicked()
        }

        ToolTip {
            visible: mouseArea.containsMouse && btn.toolTipText !== ""
            text: btn.toolTipText
            delay: 500
        }
    }

    Rectangle {
        id: surface
        anchors.fill: parent
        radius: root.cornerRadius
        color: themeVm.colorOverlayDark
        border.width: 1
        border.color: themeVm.colorOverlayBorderDark
        clip: true

        Loader {
            anchors.fill: parent
            sourceComponent: overlayVm.displayMode === "icon" ? iconComp
                           : (overlayVm.displayMode === "expanded" ? expandedComp : compactComp)
        }
    }

    Connections {
        target: captureFlow
        function onFeedbackRequested() {
            captureFeedback.restart()
        }
    }

    SequentialAnimation {
        id: captureFeedback
        loops: 1
        ColorAnimation {
            target: surface
            property: "border.color"
            to: themeVm.colorAccentDark
            duration: themeVm.reducedMotion ? 0 : themeVm.motionMsFeedback
        }
        ColorAnimation {
            target: surface
            property: "border.color"
            to: themeVm.colorOverlayBorderDark
            duration: themeVm.reducedMotion ? 0 : themeVm.motionMsFeedback
        }
    }

    Component {
        id: compactComp
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: themeVm.spacingSm + 2
            anchors.rightMargin: themeVm.spacingSm + 2
            spacing: 2

            Item {
                Layout.preferredWidth: 44
                Layout.fillHeight: true
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.SizeAllCursor
                    onPressed: root.startSystemMove()
                }
                Text {
                    anchors.centerIn: parent
                    text: "RS"
                    color: themeVm.colorSpeakingDark
                    font.weight: Font.Bold
                    font.pixelSize: themeVm.typoPlayerStatus
                }
            }

            OverlayButton {
                label: "◀"
                active: playerVm.canPrev
                onClicked: playerVm.previousSentence()
                toolTipText: { var _ = translatorVm.language; return translatorVm.translate("player.previous") }
            }

            OverlayButton {
                label: playerVm.isPlaying ? "⏸" : "▶"
                isAccent: true
                active: playerVm.isPlaying ? playerVm.canPause : playerVm.canPlay
                onClicked: playerVm.isPlaying ? playerVm.pause() : playerVm.play()
                toolTipText: {
                    var _ = translatorVm.language
                    return playerVm.isPlaying
                        ? translatorVm.translate("player.pause")
                        : translatorVm.translate("player.play")
                }
            }

            OverlayButton {
                label: "▶|"
                active: playerVm.canNext
                onClicked: playerVm.nextSentence()
                toolTipText: { var _ = translatorVm.language; return translatorVm.translate("player.next") }
            }

            OverlayButton {
                label: "■"
                active: playerVm.canStop
                onClicked: playerVm.stop()
                toolTipText: { var _ = translatorVm.language; return translatorVm.translate("player.stop") }
            }

            OverlayButton {
                id: speedChip
                property var speedSteps: [0.7, 0.75, 1.0, 1.25, 1.5, 2.0]
                label: playerVm.speed.toFixed(1) + "x"
                implicitWidth: 48
                toolTipText: { var _ = translatorVm.language; return translatorVm.translate("player.speed") }
                onClicked: {
                    var idx = speedSteps.indexOf(playerVm.speed)
                    playerVm.setSpeed(speedSteps[(idx + 1) % speedSteps.length])
                }
            }

            Item { Layout.fillWidth: true }

            OverlayButton {
                label: "⤢"
                onClicked: overlayVm.setDisplayMode("expanded")
                toolTipText: { var _ = translatorVm.language; return translatorVm.translate("overlay.expand") }
            }
        }
    }

    Component {
        id: expandedComp
        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 48
                Layout.leftMargin: themeVm.spacingLg
                Layout.rightMargin: themeVm.spacingSm + 2

                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: { var _ = translatorVm.language; return translatorVm.translate("app.title") }
                        color: themeVm.colorTextSecondaryDark
                        font.pixelSize: themeVm.typoCaption
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.SizeAllCursor
                        onPressed: root.startSystemMove()
                    }
                }
                OverlayButton {
                    label: "✕"
                    visible: overlayVm.hasTray
                    onClicked: {
                        root.hide()
                        overlayVm.setOverlayVisible(false)
                    }
                    toolTipText: { var _ = translatorVm.language; return translatorVm.translate("overlay.hide") }
                }
                OverlayButton {
                    label: "_"
                    onClicked: overlayVm.setDisplayMode("compact")
                    toolTipText: { var _ = translatorVm.language; return translatorVm.translate("overlay.compact") }
                }
                OverlayButton {
                    label: "·"
                    onClicked: overlayVm.setDisplayMode("icon")
                    toolTipText: { var _ = translatorVm.language; return translatorVm.translate("overlay.icon") }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.leftMargin: themeVm.spacingLg
                Layout.rightMargin: themeVm.spacingLg
                radius: themeVm.radiusCard - 2
                color: themeVm.colorOverlayHighlightDark

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: themeVm.spacingMd

                    Text {
                        Layout.fillWidth: true
                        visible: captureFlow.errorMessageKey !== ""
                        text: {
                            var _ = translatorVm.language
                            return translatorVm.translate(captureFlow.errorMessageKey)
                        }
                        color: themeVm.colorErrorDark
                        wrapMode: Text.WordWrap
                        font.pixelSize: themeVm.typoBody
                    }

                    Text {
                        Layout.fillWidth: true
                        visible: playerVm.errorMessage !== ""
                        text: playerVm.errorMessage
                        color: themeVm.colorErrorDark
                        wrapMode: Text.WordWrap
                        font.pixelSize: themeVm.typoCaption
                    }

                    Text {
                        Layout.fillWidth: true
                        visible: captureFlow.largeSelectionCount > 0
                        text: {
                            var _ = translatorVm.language
                            return translatorVm.translate("capture.large.message")
                        }
                        color: themeVm.colorWarningDark
                        wrapMode: Text.WordWrap
                        font.pixelSize: themeVm.typoBody
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        visible: captureFlow.largeSelectionCount > 0
                        spacing: themeVm.spacingSm

                        OverlayButton {
                            Layout.fillWidth: true
                            label: {
                                var _ = translatorVm.language
                                return translatorVm.translate("capture.large.truncate")
                            }
                            isAccent: true
                            toolTipText: label
                            onClicked: captureFlow.confirmTruncate()
                        }
                        OverlayButton {
                            Layout.fillWidth: true
                            label: {
                                var _ = translatorVm.language
                                return translatorVm.translate("capture.large.cancel")
                            }
                            toolTipText: label
                            onClicked: captureFlow.cancelPending()
                        }
                    }

                    ScrollView {
                        Layout.fillWidth: true
                        Layout.fillHeight: true

                        Text {
                            width: parent.width
                            text: {
                                if (playerVm.sentenceCount > 0) {
                                    return playerVm.currentSentenceText
                                }
                                var _ = translatorVm.language
                                return translatorVm.translate("main.text_placeholder")
                            }
                            color: themeVm.colorTextPrimaryDark
                            wrapMode: Text.WordWrap
                            font.pixelSize: themeVm.typoBody
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: themeVm.sizeCompactHeight
                Layout.leftMargin: themeVm.spacingMd
                Layout.rightMargin: themeVm.spacingMd
                spacing: 2

                OverlayButton {
                    label: "◀"
                    active: playerVm.canPrev
                    onClicked: playerVm.previousSentence()
                    toolTipText: { var _ = translatorVm.language; return translatorVm.translate("player.previous") }
                }
                OverlayButton {
                    label: playerVm.isPlaying ? "⏸" : "▶"
                    isAccent: true
                    active: playerVm.isPlaying ? playerVm.canPause : playerVm.canPlay
                    onClicked: playerVm.isPlaying ? playerVm.pause() : playerVm.play()
                    toolTipText: {
                        var _ = translatorVm.language
                        return playerVm.isPlaying
                            ? translatorVm.translate("player.pause")
                            : translatorVm.translate("player.play")
                    }
                }
                OverlayButton {
                    label: "▶|"
                    active: playerVm.canNext
                    onClicked: playerVm.nextSentence()
                    toolTipText: { var _ = translatorVm.language; return translatorVm.translate("player.next") }
                }
                OverlayButton {
                    label: "■"
                    active: playerVm.canStop
                    onClicked: playerVm.stop()
                    toolTipText: { var _ = translatorVm.language; return translatorVm.translate("player.stop") }
                }
                Item { Layout.fillWidth: true }
                Text {
                    text: playerVm.providerSummary
                    color: themeVm.colorTextSecondaryDark
                    font.pixelSize: themeVm.typoCaption
                }
                Text {
                    text: {
                        var _ = translatorVm.language
                        return translatorVm.translate("player.state." + playerVm.state)
                    }
                    color: themeVm.colorTextSecondaryDark
                    font.pixelSize: themeVm.typoCaption
                }
                OverlayButton {
                    id: expandedSpeed
                    property var speedSteps: [0.7, 0.75, 1.0, 1.25, 1.5, 2.0]
                    label: playerVm.speed.toFixed(1) + "x"
                    implicitWidth: 48
                    toolTipText: { var _ = translatorVm.language; return translatorVm.translate("player.speed") }
                    onClicked: {
                        var idx = speedSteps.indexOf(playerVm.speed)
                        playerVm.setSpeed(speedSteps[(idx + 1) % speedSteps.length])
                    }
                }
            }
        }
    }

    Component {
        id: iconComp
        Item {
            MouseArea {
                property point dragOrigin
                property point windowOrigin
                property bool moved: false

                anchors.fill: parent
                cursorShape: Qt.SizeAllCursor
                onPressed: (mouse) => {
                    dragOrigin = Qt.point(mouse.x, mouse.y)
                    windowOrigin = Qt.point(root.x, root.y)
                    moved = false
                }
                onPositionChanged: (mouse) => {
                    if (!pressed) {
                        return
                    }
                    var dx = mouse.x - dragOrigin.x
                    var dy = mouse.y - dragOrigin.y
                    if (Math.abs(dx) > 2 || Math.abs(dy) > 2) {
                        moved = true
                    }
                    root.x = windowOrigin.x + dx
                    root.y = windowOrigin.y + dy
                }
                onClicked: {
                    if (!moved) {
                        overlayVm.setDisplayMode("compact")
                    }
                }
            }
            Text {
                anchors.centerIn: parent
                text: "RS"
                color: themeVm.colorSpeakingDark
                font.pixelSize: themeVm.typoBody
                font.weight: Font.Bold
            }
            Rectangle {
                width: 10; height: 10; radius: 5
                color: playerVm.isPlaying ? themeVm.colorAccentDark : themeVm.colorTextSecondaryDark
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.margins: themeVm.spacingSm - 2
                border.width: 2
                border.color: themeVm.colorOverlayOpaqueDark
            }
        }
    }
}
