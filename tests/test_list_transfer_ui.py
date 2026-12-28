"""Opt-in GTK integration checks: GTASKS_TEST_GTK=1 with a display available."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gtasks.controllers.task_controller import TaskController
from gtasks.repositories.memory import InMemoryTaskRepository
from gtasks.repositories.registry import RepositoryRegistry
from gtasks.services.task_service import TaskService


@unittest.skipUnless(
    os.environ.get("GTASKS_TEST_GTK") == "1",
    "Requires an explicit GTK test session",
)
class ListTransferUITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gio, GLib, Gtk

        cls.Gio, cls.GLib, cls.Gtk = Gio, GLib, Gtk
        if not Gtk.init_check():
            raise unittest.SkipTest("No GTK display")
        Adw.init()
        cls.application = Adw.Application(
            application_id="io.github.rafatosta.gtasks.TransferTest",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        cls.application.register(None)

    def setUp(self):
        from gtasks.views.main_window import MainWindow

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        root = Path(__file__).resolve().parents[1]
        shutil.copy(root / "data/io.github.rafatosta.gtasks.gschema.xml", folder.name)
        subprocess.run(["glib-compile-schemas", "--strict", folder.name], check=True)
        source = self.Gio.SettingsSchemaSource.new_from_directory(
            folder.name, self.Gio.SettingsSchemaSource.get_default(), False)
        settings = self.Gio.Settings.new_full(
            source.lookup("io.github.rafatosta.gtasks", False),
            self.Gio.memory_settings_backend_new(), None)
        settings.set_boolean("sync-on-startup", False)

        self.service = TaskService(RepositoryRegistry({
            "local": InMemoryTaskRepository(), "google:a": InMemoryTaskRepository("google:a")}))
        self.local = self.service.create_list("Casa")
        self.service.create_task(self.local, "Mercado")
        self.remote = self.service.create_list("Trabalho", "google:a")
        self.controller = TaskController(
            self.service, dispatch=lambda callback: self.GLib.idle_add(
                lambda: (callback(), self.GLib.SOURCE_REMOVE)[1]))
        self.window = MainWindow(self.application, self.controller, settings)
        self.addCleanup(self.window.destroy)
        self.addCleanup(self.window.close)
        self.window.present()
        self.drain()

    def drain(self, milliseconds=80):
        loop = self.GLib.MainLoop()
        self.GLib.timeout_add(milliseconds, lambda: (loop.quit(), False)[1])
        loop.run()

    def wait(self, finished):
        for _attempt in range(100):
            self.drain(20)
            if finished():
                return
        self.fail("The operation did not finish")

    def option_labels(self, group):
        def buttons(widget):
            if isinstance(widget, self.Gtk.MenuButton):
                box = widget.get_popover().get_child()
                child = box.get_first_child()
                while child is not None:
                    yield child
                    child = child.get_next_sibling()
                return
            child = widget.get_first_child()
            while child is not None:
                yield from buttons(child)
                child = child.get_next_sibling()
        return {button.get_label(): button for button in buttons(group)}

    def test_only_local_lists_offer_export(self):
        sidebar = self.window._sidebar
        sidebar.set_accounts([("google:a", "test@example.com")])
        sidebar.set_lists([self.local, self.remote], None)
        self.assertIn("Export List…", self.option_labels(sidebar._groups["local"]))
        remote = self.option_labels(sidebar._groups["google:a"])
        self.assertIn("Edit List", remote)
        self.assertNotIn("Export List…", remote)

    def test_export_and_import_through_the_window(self):
        file = self.Gio.File.new_for_path(str(self.folder / "Casa.json"))
        export = self.option_labels(self.window._sidebar._groups["local"])["Export List…"]
        with patch("gtasks.views.main_window.choose_export_file",
                   lambda _window, _name, on_chosen, _error: on_chosen(file)):
            export.emit("clicked")
        self.wait(lambda: Path(file.get_path()).exists())
        with patch("gtasks.views.main_window.choose_import_file",
                   lambda _window, on_chosen, _error: on_chosen(file)):
            self.window.lookup_action("import-list").activate(None)
        self.wait(lambda: self.controller.selected_list is not None)
        restored = self.controller.selected_list
        self.assertEqual((restored.name, restored.source), ("Casa", "local"))
        self.assertNotEqual(restored.id, self.local.id)
        self.assertEqual([task.title for task in self.controller.get_tasks()], ["Mercado"])

    def test_file_errors_show_a_translated_message(self):
        shown = []
        self.window._show_error = shown.append
        self.window._import_list(self.Gio.File.new_for_path(str(self.folder / "missing.json")))
        self.wait(lambda: len(shown) == 1)
        self.window._export_list(
            self.local, self.Gio.File.new_for_path(str(self.folder / "missing/Casa.json")))
        self.wait(lambda: len(shown) == 2)
        self.assertEqual(shown, ["The file could not be read.", "The file could not be saved."])


if __name__ == "__main__":
    unittest.main()
