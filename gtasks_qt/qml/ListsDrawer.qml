import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.delegates as Delegates

/// The lists of every source, grouped like the GNOME sidebar. Fixed beside the tasks
/// on wide windows, a drawer on narrow ones.
Kirigami.GlobalDrawer {
    id: drawer

    required property Kirigami.ApplicationWindow window

    signal selected(string source, string listId)
    signal createRequested(string source)
    signal renameRequested(var list)
    signal deleteRequested(var list)

    modal: !window.wideScreen
    handleVisible: modal
    width: Kirigami.Units.gridUnit * 14
    leftPadding: 0
    rightPadding: 0
    topPadding: 0
    bottomPadding: 0

    Kirigami.Theme.colorSet: Kirigami.Theme.View
    Kirigami.Theme.inherit: false

    // A narrow window starts with the lists until one is chosen.
    onModalChanged: if (modal && !backend.selected.id) open()
    Component.onCompleted: if (modal && !backend.selected.id) open()

    contentItem: ColumnLayout {
        spacing: 0

        QQC2.ToolBar {
            Layout.fillWidth: true
            Layout.preferredHeight: drawer.window.pageStack.globalToolBar.preferredHeight

            contentItem: RowLayout {
                Kirigami.Heading {
                    Layout.fillWidth: true
                    Layout.leftMargin: Kirigami.Units.largeSpacing
                    level: 1
                    text: "GTasks"
                    elide: Text.ElideRight
                }
            }
        }

        QQC2.ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true

            ListView {
                id: lists
                clip: true
                model: backend.sources
                // The arrows move between the lists, not between the accounts.
                keyNavigationEnabled: false

                function entries() {
                    const found = [];
                    for (let group = 0; group < count; group++) {
                        const item = itemAtIndex(group);
                        for (let row = 0; item && row < item.entries.count; row++)
                            found.push(item.entries.itemAt(row));
                    }
                    return found;
                }

                function focusNear(entry, offset) {
                    const all = entries();
                    all[all.indexOf(entry) + offset]?.forceActiveFocus(Qt.TabFocusReason);
                }

                function reveal(entry) {
                    const top = entry.mapToItem(contentItem, 0, 0).y;
                    if (top < contentY)
                        contentY = top;
                    else if (top + entry.height > contentY + height)
                        contentY = top + entry.height - height;
                }

                delegate: ColumnLayout {
                    id: sourceGroup
                    required property var modelData
                    required property int index
                    readonly property alias entries: listEntries

                    width: ListView.view.width
                    spacing: 0

                    Kirigami.ListSectionHeader {
                        Layout.fillWidth: true
                        visible: sourceGroup.index === 1
                        text: "Google Tasks"
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: Kirigami.Units.largeSpacing
                        Layout.rightMargin: Kirigami.Units.smallSpacing
                        Layout.topMargin: Kirigami.Units.smallSpacing
                        spacing: Kirigami.Units.smallSpacing

                        Kirigami.Icon {
                            source: sourceGroup.modelData.source === "local" ? "computer" : "internet-services"
                            implicitWidth: Kirigami.Units.iconSizes.small
                            implicitHeight: implicitWidth
                        }
                        QQC2.Label {
                            Layout.fillWidth: true
                            text: sourceGroup.modelData.name
                            textFormat: Text.PlainText
                            font.bold: true
                            elide: Text.ElideRight
                            QQC2.ToolTip.text: text
                            QQC2.ToolTip.visible: truncated && sourceHover.hovered
                            HoverHandler {
                                id: sourceHover
                            }
                        }
                        QQC2.ToolButton {
                            objectName: "createListButton"
                            icon.name: "list-add"
                            text: backend.text("Create List")
                            display: QQC2.AbstractButton.IconOnly
                            enabled: !backend.busy
                            onClicked: drawer.createRequested(sourceGroup.modelData.source)
                            QQC2.ToolTip.text: text
                            QQC2.ToolTip.visible: hovered
                            QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                        }
                    }

                    Repeater {
                        id: listEntries
                        model: sourceGroup.modelData.lists

                        delegate: Delegates.RoundedItemDelegate {
                            id: listEntry
                            required property var modelData

                            objectName: "selectListButton"
                            Layout.fillWidth: true
                            text: modelData.name
                            highlighted: backend.selected.id === modelData.id && backend.selected.source === modelData.source
                            Accessible.name: modelData.name
                            activeFocusOnTab: true
                            onActiveFocusChanged: if (activeFocus) lists.reveal(listEntry)
                            Keys.onUpPressed: lists.focusNear(listEntry, -1)
                            Keys.onDownPressed: lists.focusNear(listEntry, 1)
                            Keys.onReturnPressed: clicked()
                            Keys.onEnterPressed: clicked()

                            contentItem: RowLayout {
                                spacing: Kirigami.Units.smallSpacing

                                Delegates.DefaultContentItem {
                                    Layout.fillWidth: true
                                    itemDelegate: listEntry
                                    labelItem.textFormat: Text.PlainText
                                }
                                QQC2.ToolButton {
                                    icon.name: "overflow-menu"
                                    text: backend.text("Options for {name}").replace("{name}", () => listEntry.modelData.name)
                                    display: QQC2.AbstractButton.IconOnly
                                    onClicked: listMenu.popup()
                                    QQC2.ToolTip.text: text
                                    QQC2.ToolTip.visible: hovered
                                    QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay

                                    QQC2.Menu {
                                        id: listMenu
                                        QQC2.MenuItem {
                                            text: backend.text("Edit List…")
                                            icon.name: "edit-rename"
                                            enabled: !backend.busy
                                            onTriggered: drawer.renameRequested(listEntry.modelData)
                                        }
                                        QQC2.MenuItem {
                                            text: backend.text("Delete List")
                                            icon.name: "edit-delete"
                                            enabled: listEntry.modelData.canDelete && !backend.busy
                                            onTriggered: drawer.deleteRequested(listEntry.modelData)
                                        }
                                    }
                                }
                            }

                            onClicked: {
                                drawer.selected(modelData.source, modelData.id);
                                if (drawer.modal)
                                    drawer.close();
                            }
                        }
                    }
                }

                footer: ColumnLayout {
                    width: ListView.view.width
                    spacing: 0

                    Kirigami.ListSectionHeader {
                        Layout.fillWidth: true
                        visible: backend.nativeLoginAvailable && backend.sources.length <= 1
                        text: "Google Tasks"
                    }
                    QQC2.Label {
                        Layout.fillWidth: true
                        Layout.margins: Kirigami.Units.largeSpacing
                        visible: backend.nativeLoginAvailable && backend.sources.length <= 1
                        text: backend.text("Add a Google account in Settings → Online Accounts.")
                        wrapMode: Text.Wrap
                        opacity: 0.7
                    }
                }
            }
        }

        Kirigami.InlineMessage {
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.smallSpacing
            visible: text.length > 0
            type: Kirigami.MessageType.Information
            icon.name: "view-refresh"
            text: backend.status
        }

        Kirigami.Separator {
            Layout.fillWidth: true
        }

        Repeater {
            model: drawer.window.menuActions
            delegate: Delegates.RoundedItemDelegate {
                required property var modelData
                required property int index
                Layout.fillWidth: true
                Layout.bottomMargin: index === drawer.window.menuActions.length - 1 ? Kirigami.Units.smallSpacing : 0
                action: modelData
                onClicked: if (drawer.modal) drawer.close()
            }
        }
    }
}
