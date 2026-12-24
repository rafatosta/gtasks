import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.delegates as Delegates

/// One task. Only the check box changes its completion. Clicking the row opens its
/// options and double-clicking it opens the editor, as in the GNOME interface. The
/// model also has one row that heads the completed tasks and expands them.
Delegates.RoundedItemDelegate {
    id: row

    required property var modelData
    required property Kirigami.ApplicationWindow window

    property bool expanded: false
    readonly property bool header: !!modelData.header

    signal toggleCompleted

    readonly property bool confirmed: modelData.pending !== "unconfirmed"

    width: ListView.view.width
    leftPadding: Kirigami.Units.largeSpacing + modelData.depth * Kirigami.Units.gridUnit * 1.5
    text: header ? backend.text("Completed ({count})").replace("{count}", backend.completedCount) : modelData.title
    highlighted: false
    Accessible.role: header ? Accessible.Button : Accessible.ListItem
    Accessible.name: text
    Accessible.description: modelData.description

    contentItem: RowLayout {
        spacing: Kirigami.Units.largeSpacing

        Kirigami.Icon {
            visible: row.header
            source: row.expanded ? "arrow-down" : "arrow-right"
            implicitWidth: Kirigami.Units.iconSizes.small
            implicitHeight: implicitWidth
        }

        QQC2.CheckBox {
            visible: !row.header
            checked: row.modelData.completed
            enabled: !row.modelData.pending
            Accessible.name: row.modelData.title
            onClicked: backend.apply("complete", { id: row.modelData.id, completed: checked })
            QQC2.ToolTip.text: row.modelData.completed ? backend.text("Mark as Incomplete") : backend.text("Complete Task")
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
        }

        Delegates.SubtitleContentItem {
            Layout.fillWidth: true
            itemDelegate: row
            subtitle: row.modelData.subtitle
            labelItem.textFormat: Text.PlainText
            labelItem.font.strikeout: row.modelData.completed
            labelItem.opacity: row.modelData.completed ? 0.7 : 1
            subtitleItem.textFormat: Text.PlainText
            subtitleItem.elide: Text.ElideRight
        }

        Kirigami.Icon {
            visible: !!row.modelData.recurrence
            source: "media-playlist-repeat"
            implicitWidth: Kirigami.Units.iconSizes.small
            implicitHeight: implicitWidth
            Accessible.name: backend.text("Repeat")
        }

        QQC2.ToolButton {
            visible: !row.header
            icon.name: "overflow-menu"
            text: backend.text("Options for {name}").replace("{name}", () => row.modelData.title)
            display: QQC2.AbstractButton.IconOnly
            onClicked: menu.popup(this)
            QQC2.ToolTip.text: text
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
        }
    }

    // A single click waits for the double-click interval before opening the menu.
    onClicked: header ? toggleCompleted() : menuDelay.restart()
    onDoubleClicked: {
        if (header)
            return;
        menuDelay.stop();
        if (confirmed)
            window.edit("edit", modelData);
    }

    Timer {
        id: menuDelay
        interval: Qt.styleHints.mouseDoubleClickInterval
        onTriggered: menu.popup(row, row.width - menu.implicitWidth, row.height)
    }

    QQC2.Menu {
        id: menu
        QQC2.MenuItem {
            text: backend.text("Edit Details and Date…")
            icon.name: "document-edit"
            enabled: row.confirmed
            onTriggered: row.window.edit("edit", row.modelData)
        }
        QQC2.MenuItem {
            text: backend.text("Copy Task")
            icon.name: "edit-copy"
            onTriggered: backend.copyTask(row.modelData.title, row.modelData.notes)
        }
        QQC2.MenuItem {
            text: backend.text("Add Subtask…")
            icon.name: "list-add"
            enabled: !row.modelData.parent && !row.modelData.pending && !row.modelData.assigned
            onTriggered: row.window.edit("subtask", row.modelData)
        }
        QQC2.MenuItem {
            text: backend.text("Move to Another List…")
            icon.name: "go-jump"
            enabled: row.confirmed
            onTriggered: row.window.edit("move", row.modelData)
        }
        QQC2.MenuItem {
            text: backend.text("Choose a Parent Task…")
            icon.name: "go-up"
            visible: !!row.modelData.parent && !!row.modelData.pending && row.confirmed
            height: visible ? implicitHeight : 0
            enabled: backend.canChooseParent
            onTriggered: row.window.edit("reparent", row.modelData)
        }
        QQC2.MenuItem {
            text: backend.text("Send as Standalone Task")
            icon.name: "go-first"
            visible: !!row.modelData.parent && !!row.modelData.pending && row.confirmed
            height: visible ? implicitHeight : 0
            onTriggered: backend.apply("promote", { id: row.modelData.id })
        }
        QQC2.MenuSeparator {}
        QQC2.MenuItem {
            text: backend.text("Delete Task")
            icon.name: "edit-delete"
            onTriggered: row.window.edit("delete", row.modelData)
        }
    }
}
