import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")

from gi.repository import Adw, Gio, Gtk

from gtasks.i18n import _
from gtasks.launcher import qt_available
from gtasks.preferences import (
    INTERFACES, SYNC_INTERVALS, change_interface, interface_description,
    interface_labels, interface_title, restart_description, restart_title,
    settings_error, switch_blocked,
)


def create_preferences_dialog(
    settings: Gio.Settings, *, has_draft=None, has_pending=None, restart=None, controller=None, on_accounts_changed=None
) -> Adw.PreferencesDialog:
    """Native GNOME preferences with persistent GSettings bindings."""
    dialog = Adw.PreferencesDialog()
    dialog.set_title(_("Preferences"))
    dialog_ref = dialog.weak_ref()

    page = Adw.PreferencesPage()
    dialog.add(page)

    if controller is not None:
        accounts_group = Adw.PreferencesGroup(title=_("Google Accounts"))
        page.add(accounts_group)
        login = Adw.ButtonRow(title=_("Sign in with Google"))
        browser_available = controller.browser_login_available()
        native_available = controller.native_login_available()
        if browser_available:
            accounts_group.add(login)
        accounts_group_ref = accounts_group.weak_ref()
        login_ref = login.weak_ref()
        account_rows = []

        def rebuild():
            group = accounts_group_ref()
            if group is None:
                return
            for row_ref in account_rows:
                old_row = row_ref()
                if old_row is not None:
                    group.remove(old_row)
            account_rows.clear()
            for account in controller.browser_accounts():
                row = Adw.ButtonRow(title=account.identity, end_icon_name="list-remove-symbolic",
                                    tooltip_text=_("Disconnect Google Account"), use_markup=False)
                row.connect("activated", lambda _row, subject=account.object_path: confirm(subject))
                group.add(row)
                account_rows.append(row.weak_ref())
            group.set_visible(browser_available or native_available or bool(account_rows))

        def changed(_result):
            btn = login_ref()
            if btn is not None:
                btn.set_sensitive(True)
            rebuild()
            on_accounts_changed()

        def failed(error):
            btn = login_ref()
            if btn is not None:
                btn.set_sensitive(True)
            dlg = dialog_ref()
            if dlg is not None:
                dlg.add_toast(Adw.Toast.new(str(error)))

        def connect(_row):
            btn = login_ref()
            if btn is not None:
                btn.set_sensitive(False)
            dlg = dialog_ref()
            if dlg is not None:
                dlg.add_toast(Adw.Toast.new(_("Continue in your browser.")))
            controller.connect_google_async(changed, failed)

        def confirm(subject):
            dlg = dialog_ref()
            if dlg is None:
                return
            prompt = Adw.AlertDialog.new(_("Disconnect Google Account"), _("Remove browser sign-in from this device?"))
            prompt.add_response("cancel", _("Cancel"))
            prompt.add_response("disconnect", _("Disconnect"))
            prompt.set_close_response("cancel")
            prompt.connect("response", lambda _, response: controller.disconnect_google_async(
                subject, changed, failed) if response == "disconnect" else None)
            prompt.present(dlg)

        if native_available:
            accounts_group.set_description(_("For GNOME Online Accounts, add the account in GNOME Settings."))
        login.connect("activated", connect)
        rebuild()

    sync_group = Adw.PreferencesGroup(title=_("Synchronization"))
    page.add(sync_group)

    startup = Adw.SwitchRow(
        title=_("Synchronize on Startup"),
        subtitle=_("Refresh Google accounts when GTasks starts"),
    )
    settings.bind(
        "sync-on-startup", startup, "active", Gio.SettingsBindFlags.DEFAULT
    )
    sync_group.add(startup)

    intervals = Gtk.StringList.new(
        [_("Disabled"), _("Every 5 minutes"), _("Every 15 minutes"),
         _("Every 30 minutes"), _("Every 60 minutes")]
    )
    interval = Adw.ComboRow(
        title=_("Automatic Refresh"),
        subtitle=_("Check for changes while GTasks is open"),
        model=intervals,
    )
    configured = settings.get_int("sync-interval")
    interval.set_selected(
        SYNC_INTERVALS.index(configured) if configured in SYNC_INTERVALS else 0
    )

    def change_interval(row: Adw.ComboRow, _property) -> None:
        index = row.get_selected()
        if index < len(SYNC_INTERVALS):
            settings.set_int("sync-interval", SYNC_INTERVALS[index])

    interval.connect("notify::selected", change_interval)
    sync_group.add(interval)

    display_group = Adw.PreferencesGroup(title=_("Appearance"))
    page.add(display_group)

    completed = Adw.SwitchRow(
        title=_("Show Completed Tasks"),
        subtitle=_("Show completed tasks in a collapsible section at the bottom"),
    )
    settings.bind(
        "show-completed", completed, "active", Gio.SettingsBindFlags.DEFAULT
    )
    display_group.add(completed)

    restore = Adw.SwitchRow(
        title=_("Restore Last List"),
        subtitle=_("Reopen the last selected list on startup"),
    )
    settings.bind(
        "restore-last-list", restore, "active", Gio.SettingsBindFlags.DEFAULT
    )
    display_group.add(restore)

    if restart is not None and qt_available():
        selector = Adw.ComboRow(
            title=interface_title(), subtitle=interface_description(),
            model=Gtk.StringList.new(interface_labels()),
        )
        selector.set_selected(INTERFACES.index(settings.get_string("interface")))
        display_group.add(selector)
        selector_ref = selector.weak_ref()

        def apply(preference, confirmed=False):
            dlg = dialog_ref()
            sel = selector_ref()
            if dlg is None or sel is None:
                return
            result = change_interface(
                settings, "gtk", preference, dirty=has_draft(dlg),
                pending=has_pending(), confirmed=confirmed,
            )
            if result == "restart":
                restart()
                return
            # Show only the saved value while the user decides or resolves a draft.
            with sel.handler_block(handler):
                sel.set_selected(INTERFACES.index(settings.get_string("interface")))
            if result == "confirm":
                confirmation = Adw.AlertDialog.new(restart_title(), restart_description())
                confirmation.add_response("cancel", _("Cancel"))
                confirmation.add_response("restart", _("Restart"))
                confirmation.set_default_response("cancel")
                confirmation.set_close_response("cancel")
                confirmation.set_response_appearance("restart", Adw.ResponseAppearance.SUGGESTED)
                confirmation.connect("response", lambda _, response:
                                     apply(preference, True) if response == "restart" else None)
                confirmation.present(dlg)
            elif result in ("blocked", "failed"):
                dlg.add_toast(Adw.Toast.new(switch_blocked() if result == "blocked" else settings_error()))

        def selected(row, _property):
            apply(INTERFACES[row.get_selected()])

        handler = selector.connect("notify::selected", selected)

    spelling_group = Adw.PreferencesGroup(title=_("Writing"))
    spelling = Adw.SwitchRow(
        title=_("Check Spelling"),
        subtitle=_("Underline words and offer suggestions in text fields"),
    )
    settings.bind("spell-check-enabled", spelling, "active", Gio.SettingsBindFlags.DEFAULT)
    spelling_group.add(spelling)
    page.add(spelling_group)

    offline_group = Adw.PreferencesGroup(
        title=_("Storage"),
        description=(
            _("Local lists are saved on this device. Google accounts keep a copy for offline viewing; remote changes require a connection.")
        ),
    )
    page.add(offline_group)

    return dialog
