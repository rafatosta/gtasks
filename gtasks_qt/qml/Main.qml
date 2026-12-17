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
        operation = action
        record = row
        entry.text = action === "renameList" ? row.name : action === "edit" ? row.title : ""
        notes.text = row.notes || ""
        due.text = row.due || ""
        editor.open()
        entry.forceActiveFocus()
    }
    Connections {
        target: backend
        function onMessage(message) { win.showPassiveNotification(message) }
        function onSaved() { editor.close() }
    }
    Shortcut { sequences: ["F5", "Ctrl+R"]; onActivated: backend.refresh() }
    Shortcut { sequence: "Ctrl+Q"; onActivated: win.close() }
    Shortcut { sequence: "Ctrl+,"; onActivated: preferences.open() }
    pageStack.initialPage: K.Page {
        id: page
        title: backend.selected.name || "GTasks"
        actions: [
            K.Action { text: backend.text("Refresh"); icon.name: "view-refresh"; onTriggered: backend.refresh() },
            K.Action { text: backend.text("Preferences"); icon.name: "configure"; onTriggered: preferences.open() }
        ]
        property bool showingTasks: false
        RowLayout {
            anchors.fill: parent
            ListPane {
                Layout.fillHeight: true
                Layout.preferredWidth: 250
                Layout.fillWidth: !tasksPane.visible
                visible: page.width >= 600 || !page.showingTasks
                onSelected: (source, listId) => { backend.select(source, listId); page.showingTasks = true }
                onCreateRequested: source => win.edit("createList", {source:source})
                onRenameRequested: list => win.edit("renameList", list)
                onDeleteRequested: list => win.edit("deleteList", list)
            }
            ColumnLayout {
                id: tasksPane
                Layout.fillHeight: true
                Layout.fillWidth: true
                visible: page.width >= 600 || page.showingTasks
                C.Button { visible: page.width < 600; text: backend.text("Lists"); onClicked: page.showingTasks = false }
                C.Button { enabled: !!backend.selected.id; text: backend.text("Add Task"); onClicked: win.edit("create", {}) }
                ListView {
                    Layout.fillHeight: true
                    Layout.fillWidth: true
                    clip: true
                    model: backend.tasks
                    delegate: RowLayout {
                        required property var modelData
                        width: ListView.view.width
                        C.CheckBox { checked: modelData.completed; Accessible.name: modelData.title; onClicked: backend.apply("complete",{id:modelData.id, completed:checked}) }
                        C.ItemDelegate { Layout.fillWidth: true; text: (modelData.parent ? "↳ " : "") + modelData.title; onClicked: win.edit("edit", modelData) }
                        IconButton { text: backend.text("Options"); icon.name: "view-more-symbolic"; onClicked: menu.popup()
                            C.Menu { id: menu
                                C.MenuItem { text: backend.text("Create Subtask"); onTriggered: win.edit("subtask", modelData) }
                                C.MenuItem { text: backend.text("Move Task"); onTriggered: win.edit("move", modelData) }
                                C.MenuItem { text: backend.text("Delete Task"); onTriggered: win.edit("delete", modelData) }
                            }
                        }
                    }
                }
            }
        }
    }
    C.Dialog {
        id: editor
        anchors.centerIn: parent
        modal: true
        width: Math.min(win.width - 24, 420)
        title: operation.startsWith("delete") ? backend.text("Delete") : backend.selected.name || "GTasks"
        ColumnLayout {
            anchors.fill: parent
            C.Label { visible: operation.startsWith("delete"); text: record.name || record.title || ""; textFormat: Text.PlainText }
            SpellField { id: entry; Layout.fillWidth: true; visible: !operation.startsWith("delete") && operation !== "move"; placeholderText: backend.text("Title") }
            C.TextArea { id: notes; Layout.fillWidth: true; visible: operation === "edit"; placeholderText: backend.text("Details"); wrapMode: TextEdit.Wrap }
            C.TextField { id: due; visible: operation === "edit"; placeholderText: "YYYY-MM-DD" }
            C.ComboBox { id: destination; visible: operation === "move"; textRole: "name"; valueRole: "id"; model: (backend.sources.find(x => x.source === backend.selected.source)?.lists || []).filter(x => x.id !== backend.selected.id) }
            RowLayout {
                C.Button { text: backend.text("Cancel"); onClicked: editor.close() }
                C.Button { text: backend.text(operation.startsWith("delete") ? "Delete" : "Save"); enabled: !backend.busy
                    onClicked: backend.apply(operation,{id:record.id || "",source:record.source || "",title:entry.text,notes:notes.text,due:due.text,destination:destination.currentValue || ""}) }
            }
        }
    }
    C.Dialog {
        id: preferences
        anchors.centerIn: parent
        modal: true
        title: backend.text("Preferences")
        ColumnLayout {
            Repeater {
                model: [["sync-on-startup","Synchronize on Startup"], ["show-completed","Show Completed Tasks"], ["restore-last-list","Restore Last List"], ["spell-check-enabled","Check Spelling"]]
                C.CheckBox { required property var modelData; text: backend.text(modelData[1]); checked: backend.preferences[modelData[0]]; onClicked: backend.setPreference(modelData[0], checked) }
            }
            C.Label { text: backend.text("Automatic Refresh") }
            C.ComboBox { model: [0,5,15,30,60]; currentIndex: model.indexOf(backend.preferences["sync-interval"]); onActivated: i => backend.setPreference("sync-interval", model[i]) }
            C.Label { text: backend.text("Graphical Interface") }
            C.ComboBox { model: [backend.text("Automatic"), "GNOME (GTK/Libadwaita)", "KDE Plasma (Qt/Kirigami)"]
                currentIndex: ["auto","gtk","qt"].indexOf(backend.preference)
                onActivated: index => {
                    nextGui = ["auto","gtk","qt"][index]
                    let outcome = backend.switchGui(nextGui, editor.opened, false)
                    if (outcome === "confirm") restart.open()
                    else if (outcome === "blocked") win.showPassiveNotification(backend.text("Finish editing and wait for pending operations before restarting."))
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
        standardButtons: C.Dialog.Cancel | C.Dialog.Ok
        onAccepted: backend.switchGui(nextGui, editor.opened, true)
    }
}
