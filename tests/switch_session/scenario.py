"""This file is exec'd again by the real launcher after each accepted change."""
import os
import sys
from pathlib import Path
from gtasks.core import create_settings
from gtasks.main import main

trace = Path(os.environ["SWITCH_TRACE"])
if create_settings().get_string("interface") != "qt":
    from gi.repository import GLib
    from gtasks.application import GTasksApplication, Adw
    from gtasks.preferences import interface_title

    activate = GTasksApplication.do_activate

    def widgets(parent):
        yield parent
        child = parent.get_first_child()
        while child:
            yield from widgets(child)
            child = child.get_next_sibling()

    def do_activate(app):
        activate(app)
        def choose():
            if app._controller.has_pending_operations:
                return GLib.SOURCE_CONTINUE
            assert "PySide6" not in sys.modules
            if trace.exists():
                with trace.open("a") as out:
                    out.write(f"restored {os.getpid()}\n")
                app.activate_action("quit", None)
                return GLib.SOURCE_REMOVE
            app.activate_action("preferences", None)
            window = app.props.active_window
            dialog = window.get_visible_dialog()
            selector = next(row for row in widgets(dialog)
                            if isinstance(row, Adw.ComboRow) and row.get_title() == interface_title())
            selector.set_selected(2)
            alert = window.get_visible_dialog()
            assert isinstance(alert, Adw.AlertDialog)
            assert app._settings.get_string("interface") == "auto"
            trace.write_text(f"gtk {os.getpid()}\n")
            alert.emit("response", "restart")
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(100, choose)
    import gtasks.application
    class TestApplication(GTasksApplication):
        def do_activate(self):
            do_activate(self)
    gtasks.application.GTasksApplication = TestApplication

sys.exit(main())
