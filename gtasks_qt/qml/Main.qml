import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

/// The only window. The lists live in the global drawer, fixed beside the tasks on
/// wide windows and a drawer on narrow ones. Settings and About open as layers;
/// short questions open as dialogs.
Kirigami.ApplicationWindow {
    id: win
    objectName: "mainWindow"

    // The page on screen, so windows can be told apart in the task manager.
    title: (pageStack.layers.depth > 1 ? pageStack.layers.currentItem?.title : backend.selected.name) || "GTasks"
    width: Kirigami.Units.gridUnit * 50
    height: Kirigami.Units.gridUnit * 36
    minimumWidth: Kirigami.Units.gridUnit * 20
    minimumHeight: Kirigami.Units.gridUnit * 16

    pageStack.globalToolBar.style: Kirigami.ApplicationHeaderStyle.ToolBar
    pageStack.globalToolBar.showNavigationButtons: Kirigami.ApplicationHeaderStyle.ShowBackButton
    pageStack.defaultColumnWidth: Kirigami.Units.gridUnit * 24

    /// Interface chosen in the preferences while its restart is confirmed.
    property string nextGui

    /// Whether some text typed by the user would be lost by a restart.
    readonly property bool hasDraft: taskEditor.opened || nameDialog.opened || tasksPage.draft.length > 0

    globalDrawer: ListsDrawer {
        id: drawer
        objectName: "listsDrawer"
        window: win
        onSelected: (source, listId) => {
            // Settings and About cover the tasks; leave them to show the chosen list.
            win.pageStack.layers.clear();
            backend.select(source, listId);
        }
        onCreateRequested: source => win.edit("createList", { source: source })
        onRenameRequested: list => win.edit("renameList", list)
        onDeleteRequested: list => win.edit("deleteList", list)
    }

    pageStack.initialPage: TasksPage {
        id: tasksPage
        window: win
    }

    /// Opens the editor or confirmation that matches an action on a list or task.
    function edit(action, row) {
        switch (action) {
        case "edit":
            taskEditor.load(row);
            break;
        case "createList":
        case "renameList":
        case "subtask":
            nameDialog.load(action, row);
            break;
        case "move":
        case "reparent":
            choiceDialog.load(action, row);
            break;
        case "deleteList":
        case "delete":
            deleteDialog.load(action, row);
            break;
        }
    }

    function showPreferences() {
        if (pageStack.layers.currentItem?.objectName !== "preferencesPage") {
            pageStack.layers.clear();
            pageStack.layers.push(preferencesPage);
        }
    }

    function showShortcuts() {
        shortcutsDialog.open();
    }

    function showAbout() {
        pageStack.layers.clear();
        pageStack.layers.push(aboutPage);
    }

    /// Asks to restart when the interface chosen in the preferences changes.
    function chooseInterface(value) {
        nextGui = value;
        const outcome = backend.switchGui(value, hasDraft, false);
        if (outcome === "confirm") {
            restartDialog.open();
        } else if (outcome === "blocked") {
            showPassiveNotification(backend.text("Finish editing and wait for pending operations before restarting."));
        } else if (outcome === "failed") {
            showPassiveNotification(backend.text("The preference could not be saved."));
        }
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
        function onSaved() {
            taskEditor.close();
            nameDialog.close();
            choiceDialog.close();
        }
    }

    Kirigami.Action {
        id: refreshAction
        text: backend.text("Refresh")
        tooltip: backend.text("Refresh Lists and Tasks")
        icon.name: "view-refresh"
        shortcut: "F5"
        onTriggered: backend.refresh()
    }
    Kirigami.Action {
        id: preferencesAction
        text: backend.text("Preferences")
        icon.name: "configure"
        shortcut: StandardKey.Preferences
        onTriggered: win.showPreferences()
    }
    Kirigami.Action {
        id: shortcutsAction
        text: backend.text("Keyboard Shortcuts")
        icon.name: "configure-shortcuts"
        shortcut: "Ctrl+F1"
        onTriggered: shortcutsDialog.open()
    }
    Kirigami.Action {
        id: aboutAction
        text: backend.text("About GTasks")
        icon.name: "help-about"
        onTriggered: win.showAbout()
    }
    Kirigami.Action {
        id: quitAction
        text: backend.text("Quit")
        icon.name: "application-exit"
        shortcut: StandardKey.Quit
        onTriggered: win.close()
    }
    readonly property list<Kirigami.Action> menuActions: [preferencesAction, shortcutsAction, aboutAction, quitAction]

    Shortcut {
        sequences: ["Ctrl+R"]
        onActivated: backend.refresh()
    }
    Shortcut {
        sequence: "Ctrl+?"
        onActivated: shortcutsDialog.open()
    }
    Shortcut {
        sequence: "Ctrl+,"
        onActivated: win.showPreferences()
    }
    Shortcut {
        sequence: "F10"
        onActivated: tasksPage.openMenu()
    }
    Shortcut {
        sequence: "Ctrl+W"
        onActivated: {
            for (const dialog of [restartDialog, deleteDialog, choiceDialog, nameDialog, taskEditor, shortcutsDialog]) {
                if (dialog.opened) {
                    dialog.close();
                    return;
                }
            }
            if (win.pageStack.layers.depth > 1) {
                win.pageStack.layers.pop();
                return;
            }
            win.close();
        }
    }

    TaskEditorDialog {
        id: taskEditor
    }
    NameDialog {
        id: nameDialog
    }
    ChoiceDialog {
        id: choiceDialog
    }
    DeleteDialog {
        id: deleteDialog
    }
    ShortcutsDialog {
        id: shortcutsDialog
    }

    Kirigami.PromptDialog {
        id: restartDialog
        objectName: "restartDialog"
        title: backend.text("Restart application?")
        subtitle: backend.text("The graphical interface will change after restarting GTasks. Your tasks and settings will be preserved.")
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action {
                text: backend.text("Restart")
                icon.name: "system-reboot"
                onTriggered: {
                    restartDialog.close();
                    const result = backend.switchGui(win.nextGui, win.hasDraft, true);
                    if (result === "blocked")
                        win.showPassiveNotification(backend.text("Finish editing and wait for pending operations before restarting."));
                    else if (result === "failed")
                        win.showPassiveNotification(backend.text("The preference could not be saved."));
                }
            },
            Kirigami.Action {
                text: backend.text("Cancel")
                icon.name: "dialog-cancel"
                onTriggered: restartDialog.close()
            }
        ]
    }

    Component {
        id: preferencesPage
        PreferencesPage {
            window: win
        }
    }
    Component {
        id: aboutPage
        AboutPage {}
    }
}
