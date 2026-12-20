    Loader {
        anchors.fill: parent
        z: 12
        active: root.sixConfirm && root.visible && root.sixPhoto && root.editable
        sourceComponent: Rectangle {
            color: "#000"
            anchors.fill: parent
            MouseArea { anchors.fill: parent }
            NativeMenu.MenuHeader {
                width: parent.width
                text: [{text: "4 亿像素合成"}]
                showBackArrow: true
                onClose: root.sixConfirm = false
            }
            Grid {
                anchors.horizontalCenter: parent.horizontalCenter
                y: 202; columns: 3; spacing: 7
                Repeater {
                    model: 6
                    Rectangle { width: 38; height: 30; border.width: 3; radius: 3
                        border.color: "#F2F2F2"; color: "black" }
                }
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter; y: 310
                font.pixelSize: 43; font.weight: Font.Medium
                color: "white"; text: "固定相机，先对焦再拍摄"
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter; y: 393
                font.pixelSize: 29; color: "#BDBDBD"
                text: "请使用三脚架。拍摄期间保持画面静止。"
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter; y: 451
                font.pixelSize: 27; color: "#BDBDBD"
                text: "保留 6 张 RAW，对齐后另存为 DNG。"
            }
            Rectangle { x: 44; y: 604; width: parent.width - 88; height: 1; color: "#555" }
            Rectangle { x: parent.width/2; y: 638; width: 1; height: 84; color: "#555" }
            Row {
                y: 606; height: parent.height-y; width: parent.width
                Repeater {
                    model: ["取消", "开始拍摄"]
                    Rectangle {
                        required property int index
                        required property string modelData
                        width: parent.width/2; height: parent.height
                        color: press.pressed ? "#292929" : "transparent"
                        Text { anchors.centerIn: parent; font.pixelSize: 34
                            color: parent.index === 1 ? "#FF7A36" : "white"; text: parent.modelData }
                        MouseArea {
                            id: press
                            anchors.fill: parent
                            onClicked: {
                                if (!root.sixConfirm) return
                                var submit = index === 1 && root.sixPhoto && root.editable
                                root.sixConfirm = false
                                if (submit) root.sixRequested()
                            }
                        }
                    }
                }
            }
        }
    }
}
