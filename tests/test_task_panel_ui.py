"""Opt-in GTK integration checks: GTASKS_TEST_GTK=1 with a display available."""
import os
import unittest

from gtasks.models.task import Task
from gtasks.models.task_list import TaskList


@unittest.skipUnless(
    os.environ.get("GTASKS_TEST_GTK") == "1",
    "Requires an explicit GTK test session",
)
class TaskPanelUITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, GLib, Gtk

        cls.Adw, cls.GLib, cls.Gtk = Adw, GLib, Gtk
        if not Gtk.init_check():
            raise unittest.SkipTest("No GTK display")
        Adw.init()

    def setUp(self):
        from gtasks.views.task_panel import TaskPanel

        self.toggled: list[tuple[str, bool]] = []
        self.panel = TaskPanel(
            on_add_task=lambda _title: None,
            on_toggle_task=lambda task_id, completed, _list: self.toggled.append((task_id, completed)),
            on_task_action=lambda _task, _action, _list: None,
        )
        self.window = self.Adw.Window(default_width=520, default_height=480)
        self.addCleanup(self.window.destroy)
        self.window.set_content(self.panel)
        self.window.present()
        self.drain()

    def drain(self, milliseconds: int = 50) -> None:
        loop = self.GLib.MainLoop()
        self.GLib.timeout_add(milliseconds, lambda: (loop.quit(), False)[1])
        loop.run()

    def _active_titles(self) -> list[str]:
        titles = []
        index = 0
        while row := self.panel._list_box.get_row_at_index(index):
            titles.append(row.get_title())
            index += 1
        return titles

    def _completed_titles(self) -> list[str]:
        return [row.get_title() for row in self.panel._completed_rows]

    def test_groups_completed_tasks_collapsed_by_default(self):
        task_list = TaskList(id="l1", name="Work")
        self.panel.set_list(task_list)
        self.panel.show_tasks([
            Task(id="1", list_id="l1", title="Active task"),
            Task(id="2", list_id="l1", title="Done one", completed=True),
            Task(id="3", list_id="l1", title="Done two", completed=True),
        ])
        self.drain()

        self.assertTrue(self.panel._list_box.get_visible())
        self.assertTrue(self.panel._completed_list_box.get_visible())
        self.assertFalse(self.panel._completed_expander.get_expanded())
        self.assertEqual(self.panel._completed_expander.get_title(), "Completed (2)")
        self.assertEqual(self._active_titles(), ["Active task"])
        self.assertEqual(self._completed_titles(), ["Done one", "Done two"])

    def test_expanded_state_persists_on_refresh_and_resets_on_list_switch(self):
        list_a = TaskList(id="a", name="List A")
        list_a_renamed = TaskList(id="a", name="List A Renamed")
        list_b = TaskList(id="b", name="List B")
        tasks_a = [
            Task(id="1", list_id="a", title="Pending"),
            Task(id="2", list_id="a", title="Finished", completed=True),
        ]

        self.panel.set_list(list_a)
        self.panel.show_tasks(tasks_a)
        self.panel._completed_expander.set_expanded(True)
        self.drain()
        self.assertTrue(self.panel._completed_expander.get_expanded())

        # Refreshing or renaming the same list preserves expanded state.
        self.panel.set_list(list_a_renamed)
        self.panel.show_tasks([
            *tasks_a,
            Task(id="3", list_id="a", title="Finished 2", completed=True),
        ])
        self.drain()
        self.assertTrue(self.panel._completed_expander.get_expanded())
        self.assertEqual(self.panel._completed_expander.get_title(), "Completed (2)")

        # restore_tasks() also preserves expanded state.
        self.panel.restore_tasks()
        self.drain()
        self.assertTrue(self.panel._completed_expander.get_expanded())

        # Switching to another list resets to collapsed.
        self.panel.set_list(list_b)
        self.panel.show_tasks([
            Task(id="4", list_id="b", title="Done in B", completed=True),
        ])
        self.drain()
        self.assertFalse(self.panel._completed_expander.get_expanded())
        self.assertEqual(self.panel._completed_expander.get_title(), "Completed (1)")

    def test_completed_subtask_stays_under_active_parent(self):
        task_list = TaskList(id="l1", name="Trips")
        self.panel.set_list(task_list)
        self.panel.show_tasks([
            Task(id="p", list_id="l1", title="Pack"),
            Task(id="c", list_id="l1", title="Rain jacket", completed=True, parent="p"),
        ])
        self.drain()

        self.assertTrue(self.panel._list_box.get_visible())
        self.assertFalse(self.panel._completed_list_box.get_visible())
        self.assertEqual(self._active_titles(), ["Pack", "Rain jacket"])
        self.assertEqual(self._completed_titles(), [])

    def test_all_completed_list_hides_empty_active_card(self):
        task_list = TaskList(id="l1", name="Done List")
        self.panel.set_list(task_list)
        self.panel.show_tasks([
            Task(id="1", list_id="l1", title="Already done", completed=True),
        ])
        self.drain()

        self.assertEqual(self.panel._content_stack.get_visible_child_name(), "tasks")
        self.assertFalse(self.panel._list_box.get_visible())
        self.assertTrue(self.panel._completed_list_box.get_visible())
        self.assertEqual(self.panel._completed_expander.get_title(), "Completed (1)")

    def test_removing_last_completed_task_hides_and_resets_group(self):
        task_list = TaskList(id="l1", name="Work")
        self.panel.set_list(task_list)
        self.panel.show_tasks([
            Task(id="1", list_id="l1", title="Task", completed=True),
        ])
        self.panel._completed_expander.set_expanded(True)
        self.drain()
        self.assertTrue(self.panel._completed_expander.get_expanded())

        # Uncompleting the only completed task hides and resets the expander.
        self.panel.show_tasks([
            Task(id="1", list_id="l1", title="Task", completed=False),
        ])
        self.drain()
        self.assertFalse(self.panel._completed_list_box.get_visible())
        self.assertFalse(self.panel._completed_expander.get_expanded())

        # Completing a task later starts collapsed again.
        self.panel.show_tasks([
            Task(id="1", list_id="l1", title="Task", completed=True),
        ])
        self.drain()
        self.assertTrue(self.panel._completed_list_box.get_visible())
        self.assertFalse(self.panel._completed_expander.get_expanded())

    def test_copy_task_menu_writes_clipboard_without_opening_editor(self):
        from types import SimpleNamespace
        from gtasks.views.main_window import MainWindow

        task = Task(id="1", list_id="l1", title="Reference", notes="https://example.org")
        task_list = TaskList(id="l1", name="Work")
        clipboard = self.window.get_clipboard()
        target = SimpleNamespace(
            _controller=SimpleNamespace(selected_list=task_list),
            get_clipboard=lambda: clipboard,
        )
        self.panel._on_task_action = lambda item, action, task_list: MainWindow._task_action(target, item, action, task_list)
        self.panel.set_list(task_list)
        self.panel.show_tasks([task])

        row = self.panel._list_box.get_row_at_index(0)
        pending = [row]
        while pending:
            widget = pending.pop()
            if isinstance(widget, self.Gtk.MenuButton):
                menu = widget
                break
            child = widget.get_first_child()
            while child:
                pending.append(child)
                child = child.get_next_sibling()
        else:
            self.fail("Task options menu is missing")
        menu.popup()  # The menu is built on first use.
        button = menu.get_popover().get_child().get_first_child()
        while button and button.get_label() != "Copy Task":
            button = button.get_next_sibling()
        self.assertIsNotNone(button)
        button.emit("clicked")

        result = []
        clipboard.read_text_async(None, lambda source, reply: result.append(source.read_text_finish(reply)))
        self.drain()
        self.assertEqual(result, ["Reference\n\nhttps://example.org"])

    def _rows(self):
        rows, pending = [], [self.panel._sections_box]
        while pending:
            widget = pending.pop(0)
            if isinstance(widget, self.Adw.ActionRow):
                rows.append(widget)
                continue
            child = widget.get_first_child()
            while child:
                pending.append(child)
                child = child.get_next_sibling()
        return rows

    def test_sections_report_the_list_of_each_task(self):
        from gtasks.presentation import sections_by_list

        first, second = TaskList("l1", "Home"), TaskList("l1", "Work", "google:1")
        sections = sections_by_list([
            (first, [Task("t", "l1", "Clean")]), (second, [Task("t", "l1", "Report")]),
        ], {})
        toggled = []
        self.panel._on_toggle_task = lambda *args: toggled.append(args)
        self.panel.hide_input()
        self.panel.show_sections(sections)
        rows = self._rows()
        self.assertEqual([row.get_title() for row in rows], ["Clean", "Report"])
        self.assertFalse(self.panel._add_row.get_visible())
        self.panel.show_sections(list(sections), force=False)
        self.assertEqual(self._rows(), rows)  # Unchanged content keeps its rows.

        pending = [rows[1]]
        while not isinstance(check := pending.pop(0), self.Gtk.CheckButton):
            child = check.get_first_child()
            while child:
                pending.append(child)
                child = child.get_next_sibling()
        check.set_active(True)
        self.assertEqual(toggled, [("t", True, second)])
        self.panel.restore_tasks()
        self.assertEqual(len(self._rows()), 2)

        self.panel.set_list(first)
        self.panel.show_tasks([Task("t", "l1", "Clean")])
        self.assertEqual(self._rows(), [])
        self.assertTrue(self.panel._add_row.get_visible())


if __name__ == "__main__":
    unittest.main()
