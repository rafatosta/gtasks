import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

/// Title, details, date and repetition of a task. A failed save keeps the text so
/// it can be sent again.
FormCard.FormCardDialog {
    id: dialog

    property var record: ({})
    property string error
    readonly property var rules: ["", "daily", "weekly", "monthly", "yearly"]
    readonly property bool canRepeat: !record.pending && !record.assigned && !record.parent && !record.completed
    readonly property bool needsDate: canRepeat && repeat.currentIndex > 0 && !dated.checked

    objectName: "taskEditor"
    title: backend.text("Edit Task")
    width: Math.min(parent.width - Kirigami.Units.gridUnit * 2, Kirigami.Units.gridUnit * 26)
    height: Math.min(implicitHeight, parent.height - Kirigami.Units.gridUnit * 2)
    standardButtons: QQC2.Dialog.NoButton

    function load(row) {
        record = row;
        error = "";
        title.text = row.title || "";
        notes.text = row.notes || "";
        dated.checked = !!row.due;
        date.value = row.due ? parseDay(row.due) : new Date();
        repeat.currentIndex = Math.max(0, rules.indexOf(row.recurrence || ""));
        open();
        title.forceActiveFocus();
    }

    /// Keeps the field reached with the keyboard in sight.
    function reveal(item) {
        for (let parent = item; parent !== fields; parent = parent.parent) {
            if (!parent)
                return;
        }
        const flickable = scroll.contentItem;
        const top = item.mapToItem(fields, 0, 0).y;
        if (top < flickable.contentY)
            flickable.contentY = top;
        else if (top + item.height > flickable.contentY + flickable.height)
            flickable.contentY = Math.min(top, top + item.height - flickable.height);
    }

    Connections {
        target: dialog.opened ? applicationWindow() : null
        function onActiveFocusItemChanged() {
            dialog.reveal(applicationWindow().activeFocusItem);
        }
    }

    function parseDay(text) {
        const parts = text.split("-").map(Number);
        return new Date(parts[0], parts[1] - 1, parts[2]);
    }

    function chooseDay(offset) {
        const day = new Date();
        day.setDate(day.getDate() + offset);
        date.value = day;
        dated.checked = true;
    }

    function save() {
        error = "";
        backend.apply("edit", {
            id: record.id,
            title: title.text,
            notes: notes.text,
            due: dated.checked ? Qt.formatDate(date.value, "yyyy-MM-dd") : "",
            recurrence: canRepeat ? rules[repeat.currentIndex] : null
        });
    }

    Connections {
        target: backend
        enabled: dialog.opened
        function onMessage(message) {
            dialog.error = message;
        }
    }

    // Large fonts and low windows leave less room than the fields need, so they
    // scroll above the buttons.
    contentItem: QQC2.ScrollView {
        id: scroll
        contentWidth: availableWidth
        QQC2.ScrollBar.horizontal.policy: QQC2.ScrollBar.AlwaysOff

        ColumnLayout {
            id: fields
            width: scroll.availableWidth
            spacing: 0

            FormCard.AbstractFormDelegate {
                Layout.fillWidth: true
                background: null
                contentItem: ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing
                    QQC2.Label {
                        text: backend.text("Title")
                        Layout.fillWidth: true
                    }
                    SpellField {
                        id: title
                        objectName: "titleEntry"
                        Layout.fillWidth: true
                        Accessible.name: backend.text("Title")
                        onAccepted: if (saveButton.enabled) dialog.save()
                    }
                }
            }

            FormCard.FormDelegateSeparator {}

            FormCard.AbstractFormDelegate {
                Layout.fillWidth: true
                background: null
                contentItem: ColumnLayout {
                    spacing: Kirigami.Units.smallSpacing
                    QQC2.Label {
                        text: backend.text("Details")
                        Layout.fillWidth: true
                    }
                    QQC2.ScrollView {
                        Layout.fillWidth: true
                        Layout.preferredHeight: Kirigami.Units.gridUnit * 6
                        QQC2.TextArea {
                            id: notes
                            readOnly: !!dialog.record.assigned
                            wrapMode: TextEdit.Wrap
                            placeholderText: backend.text("Details")
                            Accessible.name: backend.text("Task Details")
                            // Tab leaves the field instead of typing a tab, so the keyboard reaches the rest.
                            Keys.priority: Keys.BeforeItem
                            Keys.onTabPressed: nextItemInFocusChain(true).forceActiveFocus(Qt.TabFocusReason)
                            Keys.onBacktabPressed: nextItemInFocusChain(false).forceActiveFocus(Qt.BacktabFocusReason)
                            Component.onCompleted: backend.highlight(textDocument)
                            SpellingMenu {
                                id: notesMenu
                                editor: notes
                            }
                            TapHandler {
                                acceptedButtons: Qt.RightButton
                                onTapped: point => notesMenu.openAt(notes.positionAt(point.position.x, point.position.y), point.position.x, point.position.y)
                            }
                        }
                    }
                    QQC2.Label {
                        Layout.fillWidth: true
                        visible: !!dialog.record.assigned
                        text: backend.text("The details of this task are managed by Google.")
                        wrapMode: Text.Wrap
                        font: Kirigami.Theme.smallFont
                        opacity: 0.7
                    }
                }
            }

            FormCard.FormDelegateSeparator {}

            FormCard.FormCheckDelegate {
                id: dated
                text: backend.text("Set a Date")
                description: backend.text("The day scheduled for this task.")
            }

            FormCard.FormDateTimeDelegate {
                id: date
                enabled: dated.checked
                text: backend.text("Date")
                dateTimeDisplay: FormCard.FormDateTimeDelegate.DateTimeDisplay.Date
            }

            FormCard.AbstractFormDelegate {
                Layout.fillWidth: true
                background: null
                contentItem: RowLayout {
                    spacing: Kirigami.Units.smallSpacing
                    QQC2.Button {
                        text: backend.text("Today")
                        icon.name: "go-jump-today"
                        onClicked: dialog.chooseDay(0)
                    }
                    QQC2.Button {
                        text: backend.text("Tomorrow")
                        onClicked: dialog.chooseDay(1)
                    }
                    Item {
                        Layout.fillWidth: true
                    }
                }
            }

            FormCard.FormDelegateSeparator {
                visible: dialog.canRepeat
            }

            FormCard.FormComboBoxDelegate {
                id: repeat
                visible: dialog.canRepeat
                text: backend.text("Repeat")
                model: backend.repeatLabels()
            }

            Kirigami.InlineMessage {
                Layout.fillWidth: true
                Layout.margins: Kirigami.Units.largeSpacing
                type: Kirigami.MessageType.Error
                visible: text.length > 0
                text: dialog.needsDate ? backend.text("Set a date before repeating a task.") : dialog.error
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
            objectName: "saveEdit"
            text: backend.text("Save")
            icon.name: "document-save"
            enabled: !!title.text.trim() && !dialog.needsDate && !backend.busy
            // Not AcceptRole: the dialog stays open until the save succeeds.
            QQC2.DialogButtonBox.buttonRole: QQC2.DialogButtonBox.ApplyRole
            onClicked: dialog.save()
        }
    }
}
