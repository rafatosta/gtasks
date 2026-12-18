"""Shared GSettings values, wording and the interface-change transaction."""
from gtasks.i18n import _

INTERFACES = ("auto", "gtk", "qt")
SYNC_INTERVALS = (0, 5, 15, 30, 60)


def interface_labels():
    return (_("Automatic"), _("GNOME (GTK/Libadwaita)"), _("KDE Plasma (Qt/Kirigami)"))


def interface_title():
    return _("Graphical Interface")


def interface_description():
    return _("Choose the graphical interface used by the application. In automatic mode, the interface follows the desktop environment.")


def restart_title():
    return _("Restart application?")


def restart_description():
    return _("The graphical interface will change after restarting GTasks. Your tasks and settings will be preserved.")


def switch_blocked():
    return _("Finish editing and wait for pending operations before restarting.")


def settings_error():
    return _("The preference could not be saved.")


def change_interface(settings, current: str, preference: str, *, dirty: bool = False,
                     pending: bool = False, confirmed: bool = False) -> str:
    """Recheck at confirmation time. A draft or active operation vetoes a restart."""
    from gtasks.launcher import effective_interface

    if preference not in INTERFACES:
        raise ValueError(preference)
    changes_gui = effective_interface(preference) != current
    if changes_gui:
        if dirty or pending:
            return "blocked"
        if not confirmed:
            return "confirm"
    if not settings.set_string("interface", preference):
        return "failed"
    if changes_gui:
        settings.sync()
        return "restart"
    return "saved"
