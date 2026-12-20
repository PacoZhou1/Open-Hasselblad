    Column {
        y: header.height
        width: root.width
        visible: root.page === "guide"
        Repeater {
            model: root.page === "guide" && root.videoPrefs ? root.videoPrefs.guides : []
            delegate: Item {
                id: option
                required property int index
                required property var modelData
                readonly property bool selected: root.videoPrefs.guideIndex === index
                objectName: "x2vGuide_" + modelData.id
                width: root.width
                height: 130
                Rectangle {
                    x: 48; anchors.verticalCenter: parent.verticalCenter
                    width: 88; height: 66
                    color: "#242424"
                    radius: 3
                    Rectangle {
                        anchors.centerIn: parent
                        width: parent.width
                        height: option.modelData.ratio > 0 ? Math.round(width / option.modelData.ratio) : parent.height
                        color: "transparent"
                        border.width: 3
                        border.color: option.selected ? "#FF7A36" : "#E0E0E0"
                        radius: 2
                    }
                }
                Text {
                    x: 176; anchors.verticalCenter: parent.verticalCenter
                    text: option.modelData.title; font.pixelSize: 32; color: "white"
                }
                Text {
                    anchors.right: parent.right; anchors.rightMargin: 54
                    anchors.verticalCenter: parent.verticalCenter
                    visible: option.selected; text: "✓"; font.pixelSize: 34; color: "#FF7A36"
                }
                Rectangle { x: 48; width: parent.width-96; height: 1; anchors.bottom: parent.bottom; color: "#333" }
                MouseArea {
                    anchors.fill: parent
                    enabled: root.editable && root.videoPrefs.editable
                    onClicked: if (root.videoPrefs.save(option.index, root.videoPrefs.manualOnEntry)) root.page = ""
                }
            }
        }
        Item {
            width: parent.width; height: 84
            Text { x: 48; anchors.verticalCenter: parent.verticalCenter
                text: "遮幅仅用于取景，原片保留完整画面"; color: "#AAA"; font.pixelSize: 25 }
        }
    }
