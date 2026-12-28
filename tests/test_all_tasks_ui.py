"""Opt-in GTK checks of the All Tasks view: GTASKS_TEST_GTK=1 with a display available."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from gtasks.controllers.task_controller import TaskController
from gtasks.repositories.memory import InMemoryTaskRepository
from gtasks.repositories.registry import RepositoryRegistry
from gtasks.services.task_service import TaskService


@unittest.skipUnless(
    os.environ.get("GTASKS_TEST_GTK") == "1",
    "Requires an explicit GTK test session",
)
class AllTasksWindowUITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gio, GLib, Gtk

        cls.Adw, cls.Gio, cls.GLib, cls.Gtk = Adw, Gio, GLib, Gtk
        if not Gtk.init_check():
            raise unittest.SkipTest("No GTK display")
        Adw.init()
        cls.schemas = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.schemas.cleanup)
        schema = Path(__file__).resolve().parents[1] / "data/io.github.rafatosta.gtasks.gschema.xml"
        shutil.copy(schema, cls.schemas.name)
        subprocess.run(["glib-compile-schemas", "--strict", cls.schemas.name], check=True)
        cls.source = Gio.SettingsSchemaSource.new_from_directory(
            cls.schemas.name, Gio.SettingsSchemaSource.get_default(), False
        )
        cls.app = cls.Adw.Application(
            application_id="io.github.rafatosta.gtasks.AllTasksTest",
            flags=cls.Gio.ApplicationFlags.NON_UNIQUE,
        )
        cls.app.register(None)

    def setUp(self):
        self.settings = self.Gio.Settings.new_full(
            self.source.lookup("io.github.rafatosta.gtasks", False),
            self.Gio.memory_settings_backend_new(),
            None,
        )
        self.settings.set_boolean("sync-on-startup", False)
        self.settings.set_boolean("restore-last-list", False)
        self.settings.set_int("sync-interval", 0)
        self.service = TaskService(RepositoryRegistry({"local": InMemoryTaskRepository()}))
        self.home = self.service.create_list("Home")
        self.work = self.service.create_list("Work")
        self.service.create_task(self.home, "Clean")
        self.report = self.service.create_task(self.work, "Report")

    def open_window(self):
        from gtasks.views.main_window import MainWindow

        controller = TaskController(
            self.service, dispatch=lambda callback: self.GLib.idle_add(
                lambda: (callback(), self.GLib.SOURCE_REMOVE)[1]))
        window = MainWindow(self.app, controller, self.settings)
        self.addCleanup(lambda: (window.close(), self.drain()))
        window.present()
        self.drain()
        return window

    def drain(self, milliseconds: int = 60) -> None:
        loop = self.GLib.MainLoop()
        self.GLib.timeout_add(milliseconds, lambda: (loop.quit(), False)[1])
        loop.run()

    def titles(self, window):
        return [[row.task.title for row in section.rows]
                for section in window._task_panel._sections or []]

    def wait_for_titles(self, window, expected, timeout_ms: int = 5000):
        # Slow machines take a while to deliver the result to the main loop.
        for _ in range(timeout_ms // 50):
            if self.titles(window) == expected:
                break
            self.drain(50)
        self.assertEqual(self.titles(window), expected)

    def test_sidebar_and_menu_switch_between_the_three_views(self):
        window = self.open_window()
        sidebar = window._sidebar
        sidebar._all_row.activate()
        self.wait_for_titles(window, [["Clean"], ["Report"]])
        self.assertEqual(window._view_action.get_state().get_string(), "by-list")

        window.activate_action("win.task-view", self.GLib.Variant("s", "by-date"))
        self.assertEqual(self.titles(window), [["Clean", "Report"]])
        self.assertIsNotNone(sidebar._all_box.get_selected_row())

        group = sidebar._groups["local"]
        group._list_box.select_row(group._list_box.get_row_at_index(1))
        self.assertIsNone(sidebar._all_box.get_selected_row())
        self.assertEqual(self.titles(window), [])
        self.assertEqual(window._controller.selected_list, self.work)
        self.assertEqual(window._view_action.get_state().get_string(), "one-list")

        window._select_all_tasks()  # The last order is kept.
        self.assertEqual(window._view_action.get_state().get_string(), "by-date")
        window.activate_action("win.task-view", self.GLib.Variant("s", "one-list"))
        self.assertEqual(window._controller.selected_list, self.work)
        self.assertIsNotNone(group._list_box.get_selected_row())

    def test_completing_uses_the_list_of_the_task(self):
        window = self.open_window()
        window._controller.select_list(self.home.id)
        window._select_all_tasks()
        window._task_panel._on_toggle_task(self.report.id, True, self.work)
        self.wait_for_titles(window, [["Clean"]])
        self.assertTrue(self.service.get_tasks(self.work)[0].completed)

    def test_view_is_restored_only_with_the_last_list_preference(self):
        # Focus moves to the first sidebar row when the window opens.
        self.assertEqual(self.titles(self.open_window()), [])
        self.settings.set_string("last-source", "local")
        self.settings.set_string("last-list-id", self.work.id)
        self.settings.set_boolean("restore-last-list", True)
        window = self.open_window()
        self.assertEqual(self.titles(window), [])
        self.assertIsNone(window._sidebar._all_box.get_selected_row())
        self.assertEqual(window._controller.selected_list, self.work)

        self.settings.set_boolean("show-all-tasks", True)
        self.settings.set_boolean("restore-last-list", False)
        self.assertEqual(self.titles(self.open_window()), [])
        self.settings.set_boolean("restore-last-list", True)
        self.assertEqual(self.titles(self.open_window()), [["Clean"], ["Report"]])


if __name__ == "__main__":
    unittest.main()
