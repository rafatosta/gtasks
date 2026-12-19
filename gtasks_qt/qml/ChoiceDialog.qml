import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

/// Moves a task to another list of the same source, or gives an unsent subtask a
/// synchronized parent.
FormCard.FormCardDialog {
    id: dialog

    property string operation
    property var record: ({})
    readonly property bool reparent: operation === "reparent"
    readonly property var choices: reparent
        ? backend.tasks.filter(task => !task.pending && !task.parent && !task.assigned)
        : (backend.sources.find(group => group.source === backend.selected.source)?.lists || []).filter(list => list.id !== backend.selected.id)

    objectName: "choiceDialog"
    width: Math.min(parent.width - Kirigami.Units.gridUnit * 2, Kirigami.Units.gridUnit * 22)
    standardButtons: QQC2.Dialog.NoButton
    title: reparent ? backend.text("Choose a Parent Task") : backend.text("Move Task")

    function load(action, row) {
        operation = action;
        record = row;
        if (!choices.length) {
            applicationWindow().showPassiveNotification(reparent
                ? backend.text("Choose a synchronized top-level task.")
                : backend.text("Create another list in this account or on this device to move the task."));
            return;
        }
        destination.currentIndex = 0;
        open();
    }

    FormCard.FormTextDelegate {
        visible: !dialog.reparent
        text: backend.text("Choose a list from the same account or device.")
        textItem.wrapMode: Text.Wrap
    }

    FormCard.FormComboBoxDelegate {
        id: destination
        text: dialog.reparent ? backend.text("Tasks") : backend.text("List")
        model: dialog.choices
        textRole: dialog.reparent ? "title" : "name"
        valueRole: "id"
    }

    footer: QQC2.DialogButtonBox {
        leftPadding: Kirigami.Units.largeSpacing * 2
        rightPadding: Kirigami.Units.largeSpacing * 2
        bottomPadding: Kirigami.Units.largeSpacing * 2
        topPadding: Kirigami.Units.smallSpacing

        QQC2.Button {
            text: backend.text("Cancel")
            icon.name: "dialog-cancel"
            QQC2.DialogButtonBox.buttonRole: QQC2.DialogButtonBox.RejectRole
        }
        QQC2.Button {
            text: dialog.reparent ? backend.text("Save") : backend.text("Move")
            icon.name: dialog.reparent ? "document-save" : "go-jump"
            enabled: destination.currentIndex >= 0 && !backend.busy
            QQC2.DialogButtonBox.buttonRole: QQC2.DialogButtonBox.ApplyRole
            onClicked: backend.apply(dialog.operation, {
                id: dialog.record.id,
                destination: destination.currentValue
            })
        }
    }
}
