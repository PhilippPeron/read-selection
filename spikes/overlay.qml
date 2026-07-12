import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

Window {
    id: root
    property string displayMode: "compact"
    property bool reduceMotion: false
    property int cornerRadius: displayMode === "icon" ? 16 : 22

    width: displayMode === "icon" ? 52 : (displayMode === "expanded" ? 460 : 392)
    height: displayMode === "icon" ? 52 : (displayMode === "expanded" ? 320 : 64)
    color: "transparent"
    flags: Qt.Tool
        | Qt.FramelessWindowHint
        | Qt.WindowStaysOnTopHint
        | Qt.WindowDoesNotAcceptFocus
    visible: true
    title: "Read Selection overlay spike"

    Behavior on width {
        enabled: !root.reduceMotion
        NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
    }
    Behavior on height {
        enabled: !root.reduceMotion
        NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
    }

    Rectangle {
        anchors.fill: parent
        radius: root.cornerRadius
        color: "#EE262626"
        border.width: 1
        border.color: "#38FFFFFF"
        clip: true

        Loader {
            anchors.fill: parent
            sourceComponent: root.displayMode === "icon"
                ? iconContent
                : (root.displayMode === "expanded" ? expandedContent : compactContent)
        }
    }

    component SpikeButton: Rectangle {
        required property string label
        implicitWidth: 40
        implicitHeight: 40
        radius: 9
        color: mouse.containsMouse ? "#26FFFFFF" : "transparent"

        Text {
            anchors.centerIn: parent
            text: parent.label
            color: "#F5F5F5"
            font.pixelSize: 13
            font.weight: Font.DemiBold
        }

        HoverHandler { id: mouse }
    }

    Component {
        id: compactContent
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 10
            anchors.rightMargin: 10
            spacing: 2

            Item {
                Layout.preferredWidth: 44
                Layout.fillHeight: true
                Text {
                    anchors.centerIn: parent
                    text: "RS"
                    color: "#A9A9FF"
                    font.weight: Font.Bold
                }
            }
            SpikeButton { label: "\u25C0" }
            SpikeButton {
                label: "\u25B6"
                color: "#5B5BD6"
            }
            SpikeButton { label: "\u25B6|" }
            SpikeButton { label: "\u25A0" }
            SpikeButton {
                label: "1.0x"
                implicitWidth: 48
            }
            Item { Layout.fillWidth: true }
            SpikeButton { label: "\u2922" }
        }
    }

    Component {
        id: expandedContent
        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 48
                Layout.leftMargin: 16
                Layout.rightMargin: 10
                Text {
                    text: "Reading locally  -  Supertonic"
                    color: "#BDBDBD"
                    font.pixelSize: 12
                }
                Item { Layout.fillWidth: true }
                SpikeButton { label: "_" }
                SpikeButton { label: "x" }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.leftMargin: 16
                Layout.rightMargin: 16
                radius: 12
                color: "#18FFFFFF"
                Text {
                    anchors.fill: parent
                    anchors.margins: 16
                    text: "The current sentence is highlighted and remains centered. "
                        + "Click another sentence to continue reading from there."
                    color: "#F5F5F5"
                    wrapMode: Text.WordWrap
                    font.pixelSize: 16
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 72
                Layout.leftMargin: 12
                Layout.rightMargin: 12
                SpikeButton { label: "\u25C0" }
                SpikeButton {
                    label: "\u25B6"
                    color: "#5B5BD6"
                }
                SpikeButton { label: "\u25B6|" }
                SpikeButton { label: "\u25A0" }
                Item { Layout.fillWidth: true }
                SpikeButton {
                    label: "Talk"
                    implicitWidth: 56
                }
                SpikeButton { label: "1.0x"; implicitWidth: 48 }
            }
        }
    }

    Component {
        id: iconContent
        Item {
            Text {
                anchors.centerIn: parent
                text: "RS"
                color: "#A9A9FF"
                font.pixelSize: 15
                font.weight: Font.Bold
            }
            Rectangle {
                width: 10
                height: 10
                radius: 5
                color: "#52C7D9"
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.margins: 6
                border.width: 2
                border.color: "#262626"
            }
        }
    }
}
