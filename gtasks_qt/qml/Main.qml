import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as C
import org.kde.kirigami as K

K.ApplicationWindow {
    id: win
    visible: true
    width: 880
    height: 620
    title: "GTasks"
    property string operation
    property var record: ({})
    property string nextGui
    function edit(action, row) {
        operation = action;
        record = row;
        repeatRule.currentIndex = Math.max(0, repeatRule.rules.indexOf(row.recurrence || ""));
        entry.text = action === "renameList" ? row.name : action === "edit" ? row.title : "";
        notes.text = row.notes || "";
        due.text = row.due || "";
        editor.open();
        entry.forceActiveFocus();
    }
    Connections {
        target: backend
        function onMessage(message) {
            win.showPassiveNotification(message);
        }
        function onOccurrenceAdded() {
            win.showPassiveNotification(backend.text("Next occurrence scheduled"));
        }
        function onTaskCompleted() {
            win.showPassiveNotification(backend.text("Task completed"), "long", backend.text("Undo"), () => backend.undoCompletion());
        }
        function onTaskCreated(source, listId, title) {
            if (backend.selected.source === source && backend.selected.id === listId && quickTitle.text === title)
                quickTitle.clear();
        }
        function onSaved() {
            editor.close();
        }
    }
    Shortcut {
        sequences: ["F5", "Ctrl+R"]
        onActivated: backend.refresh()
    }
    Shortcut {
        sequences: ["Ctrl+F1", "Ctrl+?"]
        onActivated: shortcuts.open()
    }
    Shortcut {
        sequence: "Alt+Left"
        onActivated: page.showingTasks = false
    }
    Shortcut {
        sequence: "Ctrl+W"
        onActivated: {
            for (let dialog of [disconnectGoogle, googleAccounts, restart, editor, preferences, shortcuts, about]) {
                if (dialog.opened) {
                    dialog.close();
                    return;
                }
            }
            win.close();
        }
    }
    Shortcut {
        sequence: "F10"
        onActivated: appMenu.popup()
    }
    C.Menu {
        id: appMenu
        C.MenuItem {
            text: backend.text("Preferences")
            onTriggered: preferences.open()
        }
        C.MenuItem {
            text: backend.text("Keyboard Shortcuts")
            onTriggered: shortcuts.open()
        }
        C.MenuItem {
            text: backend.text("About GTasks")
            onTriggered: about.open()
        }
    }
    C.Dialog {
        id: shortcuts
        width: Math.min(win.width - 24, 400)
        anchors.centerIn: parent
        modal: true
        title: backend.text("Keyboard Shortcuts")
        standardButtons: C.Dialog.Close
        ColumnLayout {
            Repeater {
                model: [["Ctrl+Q", "Quit Application"], ["Ctrl+W", "Close Window or Dialog"], ["Ctrl+,", "Preferences"], ["F5 / Ctrl+R", "Refresh Lists and Tasks"], ["F10", "Open Main Menu"], ["Alt+←", "Go Back"]]
                C.Label {
                    required property var modelData
                    text: modelData[0] + "    " + backend.text(modelData[1])
                }
            }
        }
    }
    C.Dialog {
        id: about
        width: Math.min(win.width - 24, 320)
        anchors.centerIn: parent
        modal: true
        title: "GTasks"
        standardButtons: C.Dialog.Close
        C.Label {
            text: "GTasks 0.1.0 · GPL-3.0-or-later"
        }
    }
    Shortcut {
        sequence: "Ctrl+Q"
        onActivated: win.close()
    }
    Shortcut {
        sequence: "Ctrl+,"
        onActivated: preferences.open()
    }
    pageStack.initialPage: K.Page {
        id: page
        objectName: "tasksPage"
        title: backend.selected.name || "GTasks"
        actions: [
            K.Action {
                text: backend.text("Refresh")
                icon.name: "view-refresh"
                onTriggered: backend.refresh()
            },
            K.Action {
                text: backend.text("Preferences")
                icon.name: "configure"
                onTriggered: preferences.open()
            },
            K.Action {
                text: backend.text("Open Main Menu")
                icon.name: "application-menu"
                onTriggered: appMenu.popup()
            }
        ]
        property bool showingTasks: false
        property bool expanded: false
        property string selectedKey: backend.selected.source + "/" + backend.selected.id
        onSelectedKeyChanged: expanded = false
        RowLayout {
            anchors.fill: parent
            ListPane {
                Layout.fillHeight: true
                Layout.preferredWidth: 250
                Layout.fillWidth: !tasksPane.visible
                visible: page.width >= 600 || !page.showingTasks
                onSelected: (source, listId) => {
                    backend.select(source, listId);
                    page.showingTasks = true;
                }
                onCreateRequested: source => win.edit("createList", {
                        source: source
                    })
                onRenameRequested: list => win.edit("renameList", list)
                onDeleteRequested: list => win.edit("deleteList", list)
            }
            ColumnLayout {
                id: tasksPane
                Layout.fillHeight: true
                Layout.fillWidth: true
                visible: page.width >= 600 || page.showingTasks
                C.Button {
                    visible: page.width < 600
                    text: backend.text("Lists")
                    onClicked: page.showingTasks = false
                }
                RowLayout {
                    visible: !!backend.selected.id
                    Layout.fillWidth: true
                    SpellField {
                        id: quickTitle
                        Layout.fillWidth: true
                        placeholderText: backend.text("Add Task")
                        onAccepted: if (addTask.enabled)
                            addTask.clicked()
                    }
                    IconButton {
                        id: addTask
                        enabled: !!quickTitle.text.trim() && !backend.busy
                        text: backend.text("Add Task")
                        icon.name: "list-add"
                        onClicked: backend.apply("create", {
                            title: quickTitle.text
                        })
                    }
                }
                C.Label {
                    visible: !backend.tasks.length && !backend.busy
                    text: backend.emptyMessage
                }
                ListView {
                    Layout.fillHeight: true
                    Layout.fillWidth: true
                    clip: true
                    model: backend.tasks.filter(x => !x.completedGroup || page.expanded)
                    footer: C.Button {
                        property int count: backend.tasks.filter(x => x.completedGroup).length
                        visible: count > 0
                        text: backend.text("Completed ({count})").replace("{count}", count)
                        onClicked: page.expanded = !page.expanded
                    }
                    delegate: RowLayout {
                        required property var modelData
                        width: ListView.view.width
                        C.CheckBox {
                            checked: modelData.completed
                            enabled: !modelData.pending
                            Accessible.name: modelData.title
                            onClicked: backend.apply("complete", {
                                id: modelData.id,
                                completed: checked
                            })
                        }
                        C.ItemDelegate {
                            Layout.fillWidth: true
                            text: modelData.title
                            leftPadding: 8 + modelData.depth * 12
                            contentItem: Column {
                                C.Label {
                                    text: modelData.title
                                    textFormat: Text.PlainText
                                }
                                C.Label {
                                    text: modelData.subtitle
                                    width: parent.width
                                    elide: Text.ElideRight
                                    visible: !!text
                                    textFormat: Text.PlainText
                                    opacity: 0.75
                                }
                            }
                            onClicked: if (activeFocus && !hovered)
                                menu.popup()
                            TapHandler {
                                onSingleTapped: menu.popup()
                                onDoubleTapped: if (modelData.pending !== "unconfirmed") win.edit("edit", modelData)
                            }
                        }
                        IconButton {
                            text: backend.text("Options for {name}").replace("{name}", () => modelData.title)
                            icon.name: "view-more-symbolic"
                            onClicked: menu.popup()
                            C.Menu {
                                id: menu
                                C.MenuItem {
                                    text: backend.text("Edit Task")
                                    enabled: modelData.pending !== "unconfirmed"
                                    onTriggered: win.edit("edit", modelData)
                                }
                                C.MenuItem {
                                    text: backend.text("Copy Task")
                                    onTriggered: backend.copyTask(modelData.title, modelData.notes)
                                }
                                C.MenuItem {
                                    text: backend.text("Add Subtask")
                                    enabled: !modelData.parent && !modelData.pending && !modelData.assigned
                                    onTriggered: win.edit("subtask", modelData)
                                }
                                C.MenuItem {
                                    text: backend.text("Move Task")
                                    enabled: modelData.pending !== "unconfirmed"
                                    onTriggered: win.edit("move", modelData)
                                }
                                C.MenuItem {
                                    text: backend.text("Choose a Parent Task")
                                    visible: !!modelData.parent && !!modelData.pending && modelData.pending !== "unconfirmed"
                                    enabled: backend.tasks.some(task => !task.pending && !task.parent && !task.assigned)
                                    onTriggered: win.edit("reparent", modelData)
                                }
                                C.MenuItem {
                                    text: backend.text("Send as Standalone Task")
                                    visible: !!modelData.parent && !!modelData.pending && modelData.pending !== "unconfirmed"
                                    onTriggered: backend.apply("promote", {id: modelData.id})
                                }
                                C.MenuItem {
                                    text: backend.text("Delete Task")
                                    onTriggered: win.edit("delete", modelData)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    C.Dialog {
        id: editor
        objectName: "taskEditor"
        anchors.centerIn: parent
        modal: true
        width: Math.min(win.width - 24, 420)
        title: backend.text(({edit:"Edit Task",createList:"Create List",renameList:"Edit List",deleteList:"Delete List",delete:"Delete Task",subtask:"Add Subtask",move:"Move Task",reparent:"Choose a Parent Task"})[operation] || "Add Task")
        contentHeight: editorFields.implicitHeight
        contentItem: ColumnLayout {
            id: editorFields
            C.Label {
                visible: operation.startsWith("delete")
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: operation === "deleteList" ? backend.text("The list “{name}” and all its tasks will be deleted. This cannot be undone.").replace("{name}", () => record.name) : backend.text("The task “{title}” and its subtasks will be deleted.").replace("{title}", () => record.title) + (record.assigned ? " " + backend.text("This also deletes the task in the original Google document or space.") : "")
                textFormat: Text.PlainText
            }
            C.Label { visible: entry.visible; text: backend.text("Title") }
            SpellField {
                id: entry
                objectName: "titleEntry"
                Layout.fillWidth: true
                visible: !operation.startsWith("delete") && operation !== "move" && operation !== "reparent"
                placeholderText: backend.text("Title")
            }
            C.Label { visible: notes.visible; text: backend.text("Details") }
            C.TextArea {
                id: notes
                readOnly: !!record.assigned
                Component.onCompleted: backend.highlight(textDocument)
                SpellingMenu {
                    id: notesMenu
                    editor: notes
                }
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    onTapped: point => notesMenu.openAt(notes.positionAt(point.position.x, point.position.y), point.position.x, point.position.y)
                }
                Layout.fillWidth: true
                visible: operation === "edit"
                placeholderText: backend.text("Details")
                wrapMode: TextEdit.Wrap
            }
            C.Label { visible: due.visible; text: backend.text("Date") }
            C.TextField {
                id: due
                visible: operation === "edit"
                placeholderText: "YYYY-MM-DD"
            }
            RowLayout {
                visible: operation === "edit"
                Repeater {
                    model: ["Today", "Tomorrow"]
                    C.Button {
                        required property string modelData
                        text: backend.text(modelData)
                        onClicked: {
                            let d = new Date();
                            if (modelData === "Tomorrow")
                                d.setDate(d.getDate() + 1);
                            due.text = Qt.formatDate(d, "yyyy-MM-dd");
                        }
                    }
                }
                IconButton {
                    text: backend.text("Date")
                    icon.name: "view-calendar"
                    onClicked: calendar.open()
                }
            }
            C.Popup {
                id: calendar
                property date month: new Date()
                ColumnLayout {
                    RowLayout {
                        C.Button {
                            text: "‹"
                            onClicked: calendar.month = new Date(calendar.month.getFullYear(), calendar.month.getMonth() - 1, 1)
                        }
                        C.Label {
                            text: Qt.formatDate(calendar.month, "MMMM yyyy")
                        }
                        C.Button {
                            text: "›"
                            onClicked: calendar.month = new Date(calendar.month.getFullYear(), calendar.month.getMonth() + 1, 1)
                        }
                    }
                    C.MonthGrid {
                        month: calendar.month.getMonth()
                        year: calendar.month.getFullYear()
                        onClicked: date => {
                            due.text = Qt.formatDate(date, "yyyy-MM-dd");
                            calendar.close();
                        }
                    }
                }
            }
            C.Label {
                visible: repeatRule.visible
                text: backend.text("Repeat")
            }
            C.ComboBox {
                id: repeatRule
                property var rules: ["", "daily", "weekly", "monthly", "yearly"]
                visible: operation === "edit" && !record.pending && !record.assigned && !record.parent && !record.completed
                model: backend.repeatLabels()
                Accessible.name: backend.text("Repeat")
            }
            C.ComboBox {
                id: destination
                visible: operation === "move" || operation === "reparent"
                textRole: operation === "reparent" ? "title" : "name"
                valueRole: "id"
                model: operation === "reparent" ? backend.tasks.filter(task => !task.pending && !task.parent && !task.assigned) : (backend.sources.find(x => x.source === backend.selected.source)?.lists || []).filter(x => x.id !== backend.selected.id)
            }
            RowLayout {
                C.Button {
                    text: backend.text("Cancel")
                    onClicked: editor.close()
                }
                C.Button {
                    text: backend.text(operation.startsWith("delete") ? "Delete" : "Save")
                    enabled: !backend.busy
                    objectName: "saveEdit"
                    onClicked: backend.apply(operation, {
                        id: record.id || "",
                        source: record.source || "",
                        title: entry.text,
                        notes: notes.text,
                        due: due.text,
                        recurrence: repeatRule.visible ? repeatRule.rules[repeatRule.currentIndex] : null,
                        destination: destination.currentValue || ""
                    })
                }
            }
        }
    }
    C.Dialog {
        id: googleAccounts
        anchors.centerIn: parent
        width: Math.min(win.width - 24, 420)
        modal: true
        title: backend.text("Google Accounts")
        standardButtons: C.Dialog.Close
        contentItem: ColumnLayout {
            C.Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                visible: backend.nativeLoginAvailable
                text: backend.text("For GNOME Online Accounts, add the account in GNOME Settings.")
            }
            C.Button {
                visible: backend.browserLoginAvailable
                enabled: !backend.busy
                text: backend.text("Sign in with Google")
                onClicked: {
                    win.showPassiveNotification(backend.text("Continue in your browser."));
                    backend.connectGoogle();
                }
            }
            C.ComboBox {
                id: browserAccount
                Layout.fillWidth: true
                visible: count > 0
                model: backend.browserAccounts
                textRole: "email"
                valueRole: "id"
            }
            C.Button {
                visible: browserAccount.count > 0
                enabled: browserAccount.currentIndex >= 0 && !backend.busy
                text: backend.text("Disconnect Google Account")
                onClicked: disconnectGoogle.open()
            }
        }
    }
    C.Dialog {
        id: disconnectGoogle
        width: Math.min(win.width - 24, 390)
        anchors.centerIn: parent
        modal: true
        title: backend.text("Disconnect Google Account")
        standardButtons: C.Dialog.Cancel | C.Dialog.Ok
        C.Label { text: backend.text("Remove browser sign-in from this device?") }
        onAccepted: backend.disconnectGoogle(browserAccount.currentValue)
    }

    C.Dialog {
        id: preferences
        anchors.centerIn: parent
        modal: true
        width: Math.min(win.width - 24, 420)
        title: backend.text("Preferences")
        ColumnLayout {
            C.Button {
                visible: backend.nativeLoginAvailable || backend.browserLoginAvailable || backend.browserAccounts.length > 0
                text: backend.text("Google Accounts")
                onClicked: googleAccounts.open()
            }
            Repeater {
                model: [["sync-on-startup", "Synchronize on Startup"], ["show-completed", "Show Completed Tasks"], ["restore-last-list", "Restore Last List"], ["spell-check-enabled", "Check Spelling"]]
                C.CheckBox {
                    required property var modelData
                    text: backend.text(modelData[1])
                    checked: backend.preferences[modelData[0]]
                    onClicked: backend.setPreference(modelData[0], checked)
                }
            }
            C.Label {
                text: backend.text("Automatic Refresh")
            }
            C.ComboBox {
                model: [0, 5, 15, 30, 60]
                currentIndex: model.indexOf(backend.preferences["sync-interval"])
                onActivated: i => backend.setPreference("sync-interval", model[i])
            }
            C.Label {
                text: backend.text("Graphical Interface")
            }
            C.Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: backend.text("Choose the graphical interface used by the application. In automatic mode, the interface follows the desktop environment.")
            }
            C.ComboBox {
                model: [backend.text("Automatic"), "GNOME (GTK/Libadwaita)", "KDE Plasma (Qt/Kirigami)"]
                currentIndex: ["auto", "gtk", "qt"].indexOf(backend.preference)
                onActivated: index => {
                    nextGui = ["auto", "gtk", "qt"][index];
                    let outcome = backend.switchGui(nextGui, editor.opened || quickTitle.text.length > 0, false);
                    currentIndex = Qt.binding(() => ["auto", "gtk", "qt"].indexOf(backend.preference));
                    if (outcome === "confirm")
                        restart.open();
                    else if (outcome === "blocked")
                        win.showPassiveNotification(backend.text("Finish editing and wait for pending operations before restarting."));
                }
            }
        }
        standardButtons: C.Dialog.Close
    }
    C.Dialog {
        id: restart
        anchors.centerIn: parent
        modal: true
        title: backend.text("Restart application?")
        width: Math.min(win.width - 24, 420)
        C.Label {
            width: parent.width
            wrapMode: Text.Wrap
            text: backend.text("The graphical interface will change after restarting GTasks. Your tasks and settings will be preserved.")
        }
        footer: C.DialogButtonBox {
            C.Button {
                text: backend.text("Cancel")
                C.DialogButtonBox.buttonRole: C.DialogButtonBox.RejectRole
            }
            C.Button {
                text: backend.text("Restart")
                C.DialogButtonBox.buttonRole: C.DialogButtonBox.AcceptRole
            }
        }
        onAccepted: {
            let result = backend.switchGui(nextGui, editor.opened || quickTitle.text.length > 0, true);
            if (result === "blocked")
                win.showPassiveNotification(backend.text("Finish editing and wait for pending operations before restarting."));
            if (result === "failed")
                win.showPassiveNotification(backend.text("The preference could not be saved."));
        }
    }
}
