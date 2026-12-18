import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib

from gtasks.core import APP_ID, VERSION as APP_VERSION, create_controller, create_settings
from gtasks.launcher import fallback_reason, request_restart
from gtasks.views.main_window import MainWindow
from gtasks.views.about_dialog import create_about_dialog
from gtasks.views.preferences_dialog import create_preferences_dialog
from gtasks.views.shortcuts_dialog import create_shortcuts_dialog


class GTasksApplication(Adw.Application):
    VERSION = APP_VERSION

    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._settings = create_settings()
        self._controller = None
        self._fallback_shown = False

        preferences_action = Gio.SimpleAction.new("preferences", None)
        preferences_action.connect("activate", self._show_preferences)
        self.add_action(preferences_action)
        self.set_accels_for_action("app.preferences", ["<Primary>comma"])

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", self._quit)
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Primary>q"])

        shortcuts_action = Gio.SimpleAction.new("shortcuts", None)
        shortcuts_action.connect("activate", self._show_shortcuts)
        self.add_action(shortcuts_action)
        self.set_accels_for_action("app.shortcuts", ["<Primary>question", "<Primary>F1"])
        self.set_accels_for_action("win.close", ["<Primary>w"])
        self.set_accels_for_action("win.refresh", ["<Primary>r", "F5"])

        about_action = Gio.SimpleAction.new("about", None)
        about_action.connect("activate", self._show_about)
        self.add_action(about_action)

    def do_activate(self) -> None:
        window = self.props.active_window
        if window is None:
            self._controller = create_controller(
                dispatch=lambda callback: GLib.idle_add(
                    lambda: (callback(), GLib.SOURCE_REMOVE)[1]
                ),
            )
            window = MainWindow(
                application=self, controller=self._controller, settings=self._settings
            )
        window.present()
        if not self._fallback_shown:
            reason = fallback_reason()
            if reason:
                window.notify_fallback(reason)
            self._fallback_shown = True

    def _show_about(self, _action: Gio.SimpleAction, _parameter) -> None:
        window = self.props.active_window
        if window is None:
            return

        create_about_dialog(version=self.VERSION).present(window)

    def _show_preferences(self, _action: Gio.SimpleAction, _parameter) -> None:
        window = self.props.active_window
        if window is not None:
            def restart():
                request_restart()
                self._quit(None, None)

            create_preferences_dialog(
                self._settings, has_draft=window.has_draft,
                has_pending=lambda: self._controller.has_pending_operations,
                restart=restart, controller=self._controller,
                on_accounts_changed=lambda: window._refresh_google(force=True),
            ).present(window)

    def _quit(self, _action: Gio.SimpleAction, _parameter) -> None:
        # Close windows through their normal cleanup path before exiting.
        for window in self.get_windows():
            window.close()
        if self._controller is not None:
            self._controller.close()
        self.quit()

    def _show_shortcuts(self, _action: Gio.SimpleAction, _parameter) -> None:
        window = self.props.active_window
        if window is not None:
            create_shortcuts_dialog().present(window)
