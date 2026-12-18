import QtQuick
import QtQuick.Controls as QQC
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

QQC.ScrollView {
    id: pane
    signal selected(string source, string listId)
    signal createRequested(string source)
    signal renameRequested(var list)
    signal deleteRequested(var list)
    contentWidth: availableWidth
    clip: true

    ColumnLayout {
        width: pane.availableWidth
        spacing: Kirigami.Units.smallSpacing
        Repeater {
            model: backend.sources
            delegate: ColumnLayout {
                id: sourceGroup
                required property var modelData
                required property int index
                Layout.fillWidth: true
                spacing: 0
                Kirigami.Heading {
                    visible: sourceGroup.index === 1
                    text: "Google Tasks"
                    level: 3
                    Layout.margins: Kirigami.Units.largeSpacing
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.margins: Kirigami.Units.smallSpacing
                    Kirigami.Icon {
                        source: sourceGroup.modelData.source === "local" ? "drive-harddisk" : "network-server"
                        implicitWidth: Kirigami.Units.iconSizes.smallMedium
                        implicitHeight: implicitWidth
                    }
                    QQC.Label {
                        Layout.fillWidth: true
                        text: sourceGroup.modelData.name
                        textFormat: Text.PlainText
                        font.bold: true
                        elide: Text.ElideRight
                        QQC.ToolTip.text: text
                        QQC.ToolTip.visible: truncated && sourceHover.hovered
                        HoverHandler { id: sourceHover }
                    }
                    IconButton {
                        objectName: "createListButton"
                        icon.name: "list-add"
                        text: backend.text("Create List")
                        enabled: !backend.busy
                        onClicked: pane.createRequested(sourceGroup.modelData.source)
                    }
                }
                Repeater {
                    model: sourceGroup.modelData.lists
                    delegate: RowLayout {
                        id: listRow
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 0
                        QQC.ItemDelegate {
                            objectName: "selectListButton"
                            Layout.fillWidth: true
                            highlighted: backend.selected.id === listRow.modelData.id && backend.selected.source === listRow.modelData.source
                            contentItem: QQC.Label {
                                text: listRow.modelData.name
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                verticalAlignment: Text.AlignVCenter
                            }
                            Accessible.name: listRow.modelData.name
                            onClicked: pane.selected(listRow.modelData.source, listRow.modelData.id)
                        }
                        IconButton {
                            icon.name: "view-more-symbolic"
                            text: backend.text("Options for {name}").replace("{name}", () => listRow.modelData.name)
                            onClicked: listMenu.popup()
                            QQC.Menu {
                                id: listMenu
                                QQC.MenuItem {
                                    text: backend.text("Edit List")
                                    enabled: !backend.busy
                                    onTriggered: pane.renameRequested(listRow.modelData)
                                }
                                QQC.MenuItem {
                                    text: backend.text("Delete List")
                                    enabled: listRow.modelData.canDelete && !backend.busy
                                    onTriggered: pane.deleteRequested(listRow.modelData)
                                }
                            }
                        }
                    }
                }
            }
        }
        Kirigami.Heading {
            visible: backend.nativeLoginAvailable && backend.sources.length <= 1
            text: "Google Tasks"
            level: 3
            Layout.margins: Kirigami.Units.largeSpacing
        }
        QQC.Label {
            visible: backend.nativeLoginAvailable && backend.sources.length <= 1
            Layout.fillWidth: true
            Layout.leftMargin: Kirigami.Units.largeSpacing
            Layout.rightMargin: Kirigami.Units.largeSpacing
            text: backend.text("Add a Google account in Settings → Online Accounts.")
            wrapMode: Text.Wrap
        }
        QQC.Label {
            visible: text.length > 0
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.largeSpacing
            text: backend.status
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
        }
    }
}
