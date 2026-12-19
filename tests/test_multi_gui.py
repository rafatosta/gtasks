import os
import signal
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from gtasks.launcher import preferred_interface, _qt_result
from gtasks.preferences import change_interface


class SelectionTests(unittest.TestCase):
    def test_desktop_selection(self):
        for desktop, expected in [("ubuntu:GNOME", "gtk"), ("kDe:Plasma", "qt"),
                                  ("", "gtk"), ("other", "gtk")]:
            self.assertEqual(preferred_interface("auto", desktop), expected)
            for preference in ("gtk", "qt"):
                self.assertEqual(preferred_interface(preference, desktop), preference)

    def test_failed_startup_and_runtime_exit(self):
        self.assertTrue(_qt_result(-signal.SIGABRT, b"").startup_failed)
        self.assertFalse(_qt_result(-signal.SIGABRT, b"R").startup_failed)
        self.assertEqual(_qt_result(7, b"R").code, 7)
        self.assertTrue(_qt_result(0, b"RS").restart)

    def test_confirmation_and_active_operations(self):
        settings = Mock()
        with patch("gtasks.launcher.effective_interface", return_value="qt"):
            self.assertEqual(change_interface(settings, "gtk", "qt"), "confirm")
            for blocked in ({"dirty": True}, {"pending": True}):
                self.assertEqual(change_interface(settings, "gtk", "qt", confirmed=True, **blocked), "blocked")
            settings.set_string.assert_not_called()
            self.assertEqual(change_interface(settings, "gtk", "qt", confirmed=True), "restart")
            settings.sync.assert_called_once()

    @unittest.skipUnless(os.getenv("GTASKS_TEST_QT"), "Requires Qt and Kirigami")
    def test_breeze_icons_outside_plasma(self):
        from gtasks_qt import application
        for theme, desktop, dark, expected in [("Adwaita", "GNOME", False, "breeze"),
                                               ("", "KDE", True, "breeze-dark"),
                                               ("Papirus", "KDE", False, None)]:
            with patch.object(application, "QIcon") as icon:
                application.use_breeze_icons(theme, desktop, dark)
                icon.setFallbackThemeName.assert_called_once_with("breeze-dark" if dark else "breeze")
                if expected:
                    icon.setThemeName.assert_called_once_with(expected)
                else:
                    icon.setThemeName.assert_not_called()

    @unittest.skipUnless(os.getenv("GTASKS_TEST_QT"), "Requires Qt and Kirigami")
    def test_qml_startup_and_exit(self):
        subprocess.run([sys.executable, "-c",
                        "import runpy; runpy.run_path('tests/qt_window_session.py', run_name='__main__')"],
                       check=True, timeout=15)

    @unittest.skipUnless(os.getenv("GTASKS_TEST_QT"), "Requires Qt and Kirigami")
    def test_qt_edits_persist_in_shared_storage(self):
        import tempfile
        import time
        from pathlib import Path
        from PySide6.QtGui import QGuiApplication
        from gtasks_qt.application import Backend
        from gtasks.repositories.sqlite import SQLiteTaskRepository

        app = QGuiApplication.instance() or QGuiApplication([])
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"XDG_DATA_HOME": folder}):
            backend = Backend()
            errors = []
            backend.copyTask("Reference", "https://example.org/docs")
            self.assertEqual(app.clipboard().text(), "Reference\n\nhttps://example.org/docs")
            backend.message.connect(errors.append)
            def apply(action, **fields):
                backend.apply(action, fields)
                deadline = time.monotonic() + 3
                while backend.busy and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.001)
                self.assertFalse(backend.busy)
                self.assertFalse(errors)
            try:
                apply("createList", source="local", title="Personal")
                list_id = backend.selected["id"]
                apply("create", title="Call")
                task_id = backend.tasks[0]["id"]
                apply("edit", id=task_id, title="Call back", notes="Afternoon", due="2027-03-22")
                apply("subtask", id=task_id, title="Find number")
                apply("complete", id=task_id, completed=True)
                storage = SQLiteTaskRepository(Path(folder) / "gtasks/tasks.db")
                rows = storage.list_tasks(list_id)
                self.assertEqual((rows[0].title, rows[0].due, rows[0].notes),
                                 ("Call back", "2027-03-22", "Afternoon"))
                self.assertTrue(rows[0].completed)
                self.assertEqual(rows[1].parent, task_id)
                apply("delete", id=task_id)
                self.assertEqual(storage.list_tasks(list_id), [])
                apply("create", title="Monthly review")
                recurring_id = backend.tasks[0]["id"]
                apply("edit", id=recurring_id, title="Monthly review",
                      due="2028-01-31", recurrence="monthly")
                apply("complete", id=recurring_id, completed=True)
                old, following = storage.list_tasks(list_id)
                self.assertTrue(old.completed)
                self.assertEqual((following.due, following.recurrence), ("2028-02-29", "monthly"))
            finally:
                backend.ctrl.close()
                backend.spell.close()

    def test_temporary_extension_loss_preserves_manual_choice(self):
        from gtasks.launcher import effective_interface
        with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "GNOME"}):
            for present, expected in ((True, "qt"), (False, "gtk"), (True, "qt")):
                with patch("gtasks.launcher.qt_available", return_value=present):
                    self.assertEqual(effective_interface("qt"), expected)

    def test_rejects_incompatible_extension_before_loading_bindings(self):
        import tempfile
        from pathlib import Path
        from gtasks.launcher import discover_extension
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"GTASKS_KDE_EXTENSION": folder}):
            file = Path(folder, "frontend-api.json")
            for metadata in ('{"api": 2}', '{"api": 1, "python": "2.7"}', '{invalid'):
                file.write_text(metadata)
                extension, reason = discover_extension()
                self.assertIsNone(extension)
                self.assertTrue(reason)

    def test_runtime_error_preserves_qt_status_and_arguments(self):
        from gtasks import launcher
        try:
            from gtasks.core import create_settings
        except ImportError:
            self.skipTest("Requires Gio")
        settings = Mock()
        settings.get_string.return_value = "qt"
        args = ["gtasks", "--example", "two words"]
        with patch("gtasks.core.create_settings", return_value=settings), \
             patch.object(launcher, "discover_extension", return_value=("installed", "")), \
             patch.object(launcher, "_run_qt", return_value=launcher.QtExit(17, False, False)) as run, \
             patch.object(launcher, "_run_gtk") as gtk:
            self.assertEqual(launcher.launch(args), 17)
            run.assert_called_once_with("installed", args)
            gtk.assert_not_called()
