import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.delegates as Delegates

/// Tasks of the selected list: an entry to add one, the pending tasks with their
/// subtasks, and the completed ones in a section that can be expanded.
Kirigami.ScrollablePage {
    id: page

    required property Kirigami.ApplicationWindow window

    /// Text typed in the entry and not added yet.
    readonly property alias draft: quickTitle.text
    property bool expanded: false
    readonly property string selectedKey: backend.selected.source + "/" + backend.selected.id
    readonly property var pendingTasks: backend.tasks.filter(task => !task.completedGroup)
    readonly property var completedTasks: backend.tasks.filter(task => task.completedGroup)

    objectName: "tasksPage"
    title: backend.selected.name || backend.text("Tasks")
    onSelectedKeyChanged: expanded = false

    function openMenu() {
        mainMenu.popup(page, page.width - mainMenu.implicitWidth, 0);
    }

    actions: [
        Kirigami.Action {
            text: backend.text("Refresh")
            tooltip: backend.text("Refresh Lists and Tasks")
            icon.name: "view-refresh"
            enabled: !backend.busy
            displayHint: Kirigami.DisplayHint.KeepVisible
            onTriggered: backend.refresh()
        },
        Kirigami.Action {
            text: backend.text("Preferences")
            icon.name: "configure"
            displayHint: Kirigami.DisplayHint.AlwaysHide
            onTriggered: page.window.showPreferences()
        },
        Kirigami.Action {
            text: backend.text("Keyboard Shortcuts")
            icon.name: "configure-shortcuts"
            displayHint: Kirigami.DisplayHint.AlwaysHide
            onTriggered: page.window.showShortcuts()
        },
        Kirigami.Action {
            text: backend.text("About GTasks")
            icon.name: "help-about"
            displayHint: Kirigami.DisplayHint.AlwaysHide
            onTriggered: page.window.showAbout()
        }
    ]

    QQC2.Menu {
        id: mainMenu
        QQC2.MenuItem { action: page.window.menuActions[0] }
        QQC2.MenuItem { action: page.window.menuActions[1] }
        QQC2.MenuItem { action: page.window.menuActions[2] }
        QQC2.MenuSeparator {}
        QQC2.MenuItem { action: page.window.menuActions[3] }
    }

    Connections {
        target: backend
        function onTaskCreated(source, listId, title) {
            if (backend.selected.source === source && backend.selected.id === listId && quickTitle.text === title)
                quickTitle.clear();
        }
    }

    header: QQC2.Control {
        visible: !!backend.selected.id
        padding: Kirigami.Units.largeSpacing
        bottomPadding: Kirigami.Units.smallSpacing

        contentItem: RowLayout {
            spacing: Kirigami.Units.smallSpacing

            SpellField {
                id: quickTitle
                objectName: "quickTitle"
                Layout.fillWidth: true
                placeholderText: backend.text("Add a task")
                onAccepted: if (addTask.enabled) addTask.clicked()
            }
            QQC2.Button {
                id: addTask
                icon.name: "list-add"
                text: backend.text("Add Task")
                display: QQC2.AbstractButton.IconOnly
                enabled: !!quickTitle.text.trim() && !backend.busy
                onClicked: backend.apply("create", { title: quickTitle.text })
                QQC2.ToolTip.text: text
                QQC2.ToolTip.visible: hovered
                QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
            }
        }
    }

    ListView {
        id: taskList
        objectName: "taskList"
        model: page.pendingTasks.concat(page.expanded ? page.completedTasks : [])
        currentIndex: -1
        reuseItems: false

        delegate: TaskDelegate {
            window: page.window
        }

        footer: Delegates.RoundedItemDelegate {
            width: ListView.view.width
            visible: page.completedTasks.length > 0
            height: visible ? implicitHeight : 0
            icon.name: page.expanded ? "arrow-down" : "arrow-right"
            text: backend.text("Completed ({count})").replace("{count}", page.completedTasks.length)
            Accessible.role: Accessible.Button
            onClicked: page.expanded = !page.expanded
        }

        Kirigami.PlaceholderMessage {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.gridUnit * 4
            visible: taskList.count === 0 && page.completedTasks.length === 0 && !backend.busy
            icon.name: backend.selected.id ? "checkmark" : "view-list-details"
            text: backend.emptyMessage
            helpfulAction: Kirigami.Action {
                enabled: !backend.selected.id && page.window.globalDrawer.modal
                text: backend.text("Lists")
                icon.name: "view-list-details"
                onTriggered: page.window.globalDrawer.open()
            }
        }

        Kirigami.LoadingPlaceholder {
            anchors.centerIn: parent
            visible: taskList.count === 0 && backend.busy
        }
    }
}
