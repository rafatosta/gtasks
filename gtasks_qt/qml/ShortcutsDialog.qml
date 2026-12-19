import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

/// The keyboard shortcuts of the window, with the same entries as GNOME.
FormCard.FormCardDialog {
    id: dialog

    objectName: "shortcutsDialog"
    title: backend.text("Keyboard Shortcuts")
    width: Math.min(parent.width - Kirigami.Units.gridUnit * 2, Kirigami.Units.gridUnit * 24)
    standardButtons: QQC2.Dialog.Close

    Repeater {
        model: [
            [backend.text("Preferences"), "Ctrl+,"],
            [backend.text("Keyboard Shortcuts"), "Ctrl+?"],
            [backend.text("Refresh Lists and Tasks"), "F5"],
            [backend.text("Close Window or Dialog"), "Ctrl+W"],
            [backend.text("Quit Application"), "Ctrl+Q"],
            [backend.text("Open Main Menu"), "F10"],
            [backend.text("Go Back"), "Alt+Left"],
            [backend.text("Close Dialog or Menu"), "Esc"]
        ]

        delegate: FormCard.FormTextDelegate {
            required property var modelData
            text: modelData[0]
            trailing: QQC2.Label {
                text: modelData[1]
                font.family: "monospace"
                opacity: 0.8
            }
        }
    }
}
