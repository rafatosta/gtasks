import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

/// Confirms deleting a list with its tasks, or a task with its subtasks.
Kirigami.PromptDialog {
    id: dialog

    property string operation
    property var record: ({})

    objectName: "deleteDialog"
    dialogType: Kirigami.PromptDialog.Warning
    title: operation === "deleteList" ? backend.text("Delete List?") : backend.text("Delete Task?")
    subtitle: operation === "deleteList"
        ? backend.text("The list “{name}” and all its tasks will be deleted. This cannot be undone.").replace("{name}", () => record.name)
        : backend.text("The task “{title}” and its subtasks will be deleted.").replace("{title}", () => record.title)
          + (record.assigned ? " " + backend.text("This also deletes the task in the original Google document or space.") : "")
    standardButtons: Kirigami.Dialog.NoButton

    function load(action, row) {
        operation = action;
        record = row;
        open();
    }

    customFooterActions: [
        Kirigami.Action {
            text: backend.text("Delete")
            icon.name: "edit-delete"
            enabled: !backend.busy
            onTriggered: {
                backend.apply(dialog.operation, {
                    id: dialog.record.id || "",
                    source: dialog.record.source || ""
                });
                dialog.close();
            }
        },
        Kirigami.Action {
            text: backend.text("Cancel")
            icon.name: "dialog-cancel"
            onTriggered: dialog.close()
        }
    ]
}
