import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

/// Asks for one name: a new list, a list's new name or a subtask.
FormCard.FormCardDialog {
    id: dialog

    property string operation
    property var record: ({})

    objectName: "nameDialog"
    width: Math.min(parent.width - Kirigami.Units.gridUnit * 2, Kirigami.Units.gridUnit * 22)
    standardButtons: QQC2.Dialog.NoButton
    title: ({ createList: backend.text("New List"), renameList: backend.text("Edit List"), subtask: backend.text("Add Subtask") })[operation] || ""

    function load(action, row) {
        operation = action;
        record = row;
        name.text = action === "renameList" ? row.name : action === "createList" ? backend.text("New List") : "";
        open();
        name.forceActiveFocus();
        name.selectAll();
    }

    function save() {
        backend.apply(operation, {
            id: record.id || "",
            source: record.source || "",
            title: name.text
        });
    }

    FormCard.AbstractFormDelegate {
        Layout.fillWidth: true
        background: null
        contentItem: ColumnLayout {
            spacing: Kirigami.Units.smallSpacing
            QQC2.Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                text: dialog.operation === "subtask"
                    ? backend.text("In “{title}”.").replace("{title}", () => dialog.record.title)
                    : dialog.operation === "createList" ? backend.text("Choose a name for the list.") : backend.text("Change the name of the list.")
            }
            SpellField {
                id: name
                objectName: "nameField"
                Layout.fillWidth: true
                placeholderText: dialog.operation === "subtask" ? backend.text("Subtask Title") : ""
                onAccepted: if (saveButton.enabled) dialog.save()
            }
        }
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
            id: saveButton
            objectName: "saveName"
            text: ({ createList: backend.text("Create"), subtask: backend.text("Add") })[dialog.operation] || backend.text("Save")
            icon.name: dialog.operation === "renameList" ? "document-save" : "list-add"
            enabled: !!name.text.trim() && !backend.busy
            QQC2.DialogButtonBox.buttonRole: QQC2.DialogButtonBox.ApplyRole
            onClicked: dialog.save()
        }
    }
}
