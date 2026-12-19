import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.formcard as FormCard

/// GTasks settings, with the groups of the GNOME preferences. Every change is saved
/// at once, as Plasma settings pages do; there is no Apply button.
FormCard.FormCardPage {
    id: page

    required property Kirigami.ApplicationWindow window

    readonly property var preferences: backend.preferences
    readonly property var intervals: [0, 5, 15, 30, 60]
    readonly property var interfaces: ["auto", "gtk", "qt"]
    readonly property bool accountsVisible: backend.nativeLoginAvailable || backend.browserLoginAvailable || backend.browserAccounts.length > 0

    objectName: "preferencesPage"
    title: backend.text("Preferences")

    FormCard.FormHeader {
        visible: page.accountsVisible
        title: backend.text("Google Accounts")
    }

    FormCard.FormCard {
        visible: page.accountsVisible

        FormCard.FormTextDelegate {
            visible: backend.nativeLoginAvailable
            text: backend.text("For GNOME Online Accounts, add the account in GNOME Settings.")
            textItem.wrapMode: Text.Wrap
        }

        FormCard.FormButtonDelegate {
            visible: backend.browserLoginAvailable
            enabled: !backend.busy
            icon.name: "im-google"
            text: backend.text("Sign in with Google")
            onClicked: {
                page.window.showPassiveNotification(backend.text("Continue in your browser."));
                backend.connectGoogle();
            }
        }

        Repeater {
            model: backend.browserAccounts
            delegate: FormCard.FormTextDelegate {
                required property var modelData
                text: modelData.email
                textItem.textFormat: Text.PlainText
                trailing: QQC2.ToolButton {
                    icon.name: "list-remove"
                    text: backend.text("Disconnect Google Account")
                    display: QQC2.AbstractButton.IconOnly
                    enabled: !backend.busy
                    onClicked: {
                        disconnectDialog.subject = modelData.id;
                        disconnectDialog.open();
                    }
                    QQC2.ToolTip.text: text
                    QQC2.ToolTip.visible: hovered
                    QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
                }
            }
        }
    }

    FormCard.FormHeader {
        title: backend.text("Synchronization")
    }

    FormCard.FormCard {
        FormCard.FormSwitchDelegate {
            text: backend.text("Synchronize on Startup")
            description: backend.text("Refresh Google accounts when GTasks starts")
            checked: page.preferences["sync-on-startup"]
            onToggled: backend.setPreference("sync-on-startup", checked)
        }

        FormCard.FormDelegateSeparator {}

        FormCard.FormComboBoxDelegate {
            text: backend.text("Automatic Refresh")
            description: backend.text("Check for changes while GTasks is open")
            model: [backend.text("Disabled"), backend.text("Every 5 minutes"), backend.text("Every 15 minutes"),
                    backend.text("Every 30 minutes"), backend.text("Every 60 minutes")]
            currentIndex: Math.max(0, page.intervals.indexOf(page.preferences["sync-interval"]))
            onActivated: index => backend.setPreference("sync-interval", page.intervals[index])
        }
    }

    FormCard.FormHeader {
        title: backend.text("Appearance")
    }

    FormCard.FormCard {
        FormCard.FormSwitchDelegate {
            text: backend.text("Show Completed Tasks")
            description: backend.text("Show completed tasks in a collapsible section at the bottom")
            checked: page.preferences["show-completed"]
            onToggled: backend.setPreference("show-completed", checked)
        }

        FormCard.FormDelegateSeparator {}

        FormCard.FormSwitchDelegate {
            text: backend.text("Restore Last List")
            description: backend.text("Reopen the last selected list on startup")
            checked: page.preferences["restore-last-list"]
            onToggled: backend.setPreference("restore-last-list", checked)
        }

        FormCard.FormDelegateSeparator {}

        FormCard.FormComboBoxDelegate {
            id: interfaceChoice
            objectName: "interfaceChoice"
            text: backend.text("Graphical Interface")
            description: backend.text("Choose the graphical interface used by the application. In automatic mode, the interface follows the desktop environment.")
            model: [backend.text("Automatic"), backend.text("GNOME (GTK/Libadwaita)"), backend.text("KDE Plasma (Qt/Kirigami)")]
            currentIndex: page.interfaces.indexOf(backend.preference)
            onActivated: index => {
                page.window.chooseInterface(page.interfaces[index]);
                // Show the saved value while the restart is confirmed or refused.
                currentIndex = Qt.binding(() => page.interfaces.indexOf(backend.preference));
            }
        }
    }

    FormCard.FormHeader {
        title: backend.text("Writing")
    }

    FormCard.FormCard {
        FormCard.FormSwitchDelegate {
            text: backend.text("Check Spelling")
            description: backend.text("Underline words and offer suggestions in text fields")
            checked: page.preferences["spell-check-enabled"]
            onToggled: backend.setPreference("spell-check-enabled", checked)
        }
    }

    FormCard.FormHeader {
        title: backend.text("Storage")
    }

    FormCard.FormSectionText {
        text: backend.text("Local lists are saved on this device. Google accounts keep a copy for offline viewing; remote changes require a connection.")
    }

    Kirigami.PromptDialog {
        id: disconnectDialog
        property string subject
        title: backend.text("Disconnect Google Account")
        subtitle: backend.text("Remove browser sign-in from this device?")
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action {
                text: backend.text("Disconnect")
                icon.name: "list-remove"
                onTriggered: {
                    backend.disconnectGoogle(disconnectDialog.subject);
                    disconnectDialog.close();
                }
            },
            Kirigami.Action {
                text: backend.text("Cancel")
                icon.name: "dialog-cancel"
                onTriggered: disconnectDialog.close()
            }
        ]
    }
}
