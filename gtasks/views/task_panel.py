from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk, Pango

from gtasks.i18n import _
from gtasks.models.task import Task
from gtasks.models.task_list import TaskList
from gtasks.views.spellcheck import attach_entry_spellcheck
from gtasks.presentation import TaskSection, partition_tasks, task_subtitle


def _task_menu(task: Task, on_task_action: Callable[[Task, str], None]) -> Gtk.Popover:
    popup = Gtk.Popover()
    actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    for label, action in ((_("Edit Details and Date"), "edit"),
                          (_("Copy Task"), "copy"),
                          (_("Add Subtask"), "subtask"),
                          (_("Move to Another List"), "move"),
                          (_("Choose a Parent Task"), "reparent"),
                          (_("Send as Standalone Task"), "promote"),
                          (_("Delete Task"), "delete")):
        if action in ("promote", "reparent") and (not task.pending or not task.parent):
            continue
        button = Gtk.Button(label=label)
        button.add_css_class("flat")
        if action == "delete":
            button.add_css_class("destructive-action")
        if ((action == "subtask" and (task.assigned or task.parent or task.pending))
                or (task.pending == "unconfirmed" and action in ("edit", "move", "promote", "reparent"))):
            button.set_sensitive(False)
        def activate(btn, item=task, name=action, callback=on_task_action):
            popover = btn.get_ancestor(Gtk.Popover)
            if popover is not None:
                popover.popdown()
            callback(item, name)
        button.connect("clicked", activate)
        actions.append(button)
    popup.set_child(actions)
    return popup


class TaskPanel(Gtk.Box):
    """Displays the selected list, or sections of several lists, and emits user actions."""

    def __init__(
        self,
        on_add_task: Callable[[str], None],
        on_toggle_task: Callable[[str, bool, TaskList | None], None],
        on_task_action: Callable[[Task, str, TaskList | None], None] | None = None,
        settings: Gio.Settings | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self._on_task_action = on_task_action
        self._on_add_task = on_add_task
        self._on_toggle_task = on_toggle_task
        self._task_list: TaskList | None = None
        self._tasks: list[Task] = []
        self._sections: list[TaskSection] | None = None
        self._sections_note = ""
        self._empty_message: str | None = None
        self._current_list_key: tuple[str, str] | None = None
        self._completed_expanded = False
        self._completed_rows: list[Gtk.Widget] = []
        self.set_hexpand(True)
        self.set_margin_top(24)
        self.set_margin_bottom(24)
        self.set_margin_start(18)
        self.set_margin_end(18)

        add_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        add_row.set_margin_start(6)
        add_row.set_margin_end(6)
        self._entry = Gtk.Entry(
            placeholder_text=_("Add a task"), hexpand=True
        )
        attach_entry_spellcheck(self._entry, settings)
        self._entry.set_width_chars(1)
        self._entry.connect("activate", self._submit_task)
        add_row.append(self._entry)

        self._add_button = Gtk.Button(icon_name="list-add-symbolic")
        self._add_button.set_tooltip_text(_("Add Task"))
        self._add_button.connect("clicked", self._submit_task)
        add_row.append(self._add_button)
        self._add_row = add_row
        self.append(add_row)

        self._list_box = Gtk.ListBox()
        self._list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self._list_box.set_valign(Gtk.Align.START)
        self._list_box.add_css_class("boxed-list")

        self._completed_expander = Adw.ExpanderRow(use_markup=False)
        self._completed_expander.set_expanded(False)
        self._completed_expander.connect(
            "notify::expanded", self._on_completed_expanded_changed
        )
        self._completed_list_box = Gtk.ListBox()
        self._completed_list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self._completed_list_box.set_valign(Gtk.Align.START)
        self._completed_list_box.add_css_class("boxed-list")
        self._completed_list_box.append(self._completed_expander)
        self._completed_list_box.set_visible(False)

        # Keep the card's border and shadow inside the scrollable viewport.
        list_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        for side in ("top", "bottom", "start", "end"):
            getattr(list_content, f"set_margin_{side}")(6)
        list_content.append(self._list_box)
        list_content.append(self._completed_list_box)
        self._sections_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24, visible=False)
        list_content.append(self._sections_box)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_child(list_content)

        self._empty_page = Adw.StatusPage(
            icon_name="view-list-symbolic", title=_("Create a List to Get Started")
        )
        self._empty_page.add_css_class("compact")
        self._content_stack = Gtk.Stack(vexpand=True)
        self._content_stack.add_named(scroll, "tasks")
        self._content_stack.add_named(self._empty_page, "empty")
        self._content_stack.set_visible_child_name("empty")
        self.append(self._content_stack)
        self.set_input_enabled(False)

    def set_list(self, task_list: TaskList | None) -> None:
        key = (task_list.source, task_list.id) if task_list is not None else None
        if key != self._current_list_key:
            self._current_list_key = key
            self._set_completed_expanded(False)
        self._task_list = task_list
        self._add_row.set_visible(True)
        self.set_input_enabled(task_list is not None)

    def set_input_enabled(self, enabled: bool) -> None:
        self._entry.set_sensitive(enabled)
        self._add_button.set_sensitive(enabled)

    def clear_entry(self) -> None:
        self._entry.set_text("")

    def show_message(self, message: str) -> None:
        self._tasks = []
        self._empty_message = None
        self._sections = None
        self._clear_rows()
        self._list_box.set_visible(False)
        self._completed_list_box.set_visible(False)
        self._empty_page.set_title(message)
        self._content_stack.set_visible_child_name("empty")

    def show_tasks(
        self, tasks: list[Task], empty_message: str | None = None
    ) -> None:
        self._tasks = list(tasks)
        self._sections = None
        self._empty_message = empty_message
        expanded = self._completed_expanded
        self._clear_rows()
        self._empty_page.set_title(empty_message if empty_message is not None else _("This List Has No Tasks"))
        self._content_stack.set_visible_child_name("tasks" if tasks else "empty")
        by_id = {task.id: task for task in tasks}
        active_ordered, completed_ordered = partition_tasks(tasks)
        for task, depth in active_ordered:
            self._list_box.append(self._build_task_row(
                task, depth, self._task_list, task_subtitle(task, by_id)))
        self._list_box.set_visible(bool(active_ordered))
        if completed_ordered:
            self._completed_expander.set_title(
                _("Completed ({count})").format(count=len(completed_ordered))
            )
            for task, depth in completed_ordered:
                row = self._build_task_row(
                    task, depth, self._task_list, task_subtitle(task, by_id))
                self._completed_expander.add_row(row)
                self._completed_rows.append(row)
            self._set_completed_expanded(expanded)
            self._completed_list_box.set_visible(True)
        else:
            self._set_completed_expanded(False)
            self._completed_list_box.set_visible(False)

    def hide_input(self) -> None:
        """Several lists are shown, so a new task would have no destination."""
        self._add_row.set_visible(False)
        self.set_input_enabled(False)

    def show_sections(
        self, sections: list[TaskSection], note: str = "", *, force: bool = True
    ) -> None:
        """Show tasks of several lists; without force, identical content is kept."""
        if not force and sections == self._sections and note == self._sections_note:
            return
        self._tasks = []
        self._sections = list(sections)
        self._sections_note = note
        self._clear_rows()
        self._list_box.set_visible(False)
        self._completed_list_box.set_visible(False)
        for section in sections:
            self._sections_box.append(self._build_section(section))
        if note:
            label = Gtk.Label(label=note, xalign=0, wrap=True)
            label.add_css_class("dim-label")
            self._sections_box.append(label)
        self._sections_box.set_visible(True)
        self._content_stack.set_visible_child_name("tasks")

    def _build_section(self, section: TaskSection) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        title = Gtk.Label(label=section.title, xalign=0, wrap=True,
                          wrap_mode=Pango.WrapMode.WORD_CHAR,
                          accessible_role=Gtk.AccessibleRole.HEADING)
        title.add_css_class("heading")
        box.append(title)
        if section.subtitle:
            subtitle = Gtk.Label(label=section.subtitle, xalign=0, ellipsize=Pango.EllipsizeMode.END)
            subtitle.add_css_class("dim-label")
            subtitle.add_css_class("caption")
            box.append(subtitle)
        rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        rows.add_css_class("boxed-list")
        rows.update_property([Gtk.AccessibleProperty.LABEL], [section.title])
        for item in section.rows:
            rows.append(self._build_task_row(item.task, item.depth, item.task_list, item.subtitle))
        box.append(rows)
        return box

    def _build_task_row(
        self, task: Task, depth: int, task_list: TaskList | None, subtitle: str
    ) -> Adw.ActionRow:
        row = Adw.ActionRow(use_markup=False, title_lines=0)
        row.set_title(task.title)
        row.set_subtitle(subtitle)
        row.set_subtitle_lines(2)
        check = Gtk.CheckButton(active=task.completed)
        check.set_sensitive(not task.pending)
        check.set_valign(Gtk.Align.CENTER)
        check.set_tooltip_text(_("Mark as Incomplete") if task.completed else _("Complete Task"))
        check.update_property([Gtk.AccessibleProperty.LABEL], [task.title])
        check.connect("toggled", self._task_toggled, task.id, task_list)
        check.set_margin_start(min(depth, 2) * 12)
        row.add_prefix(check)
        if task.completed:
            row.add_css_class("dim-label")
        if self._on_task_action is not None:
            def on_task_action(item, action, callback=self._on_task_action):
                callback(item, action, task_list)
            menu = Gtk.MenuButton(icon_name="view-more-symbolic", valign=Gtk.Align.CENTER)
            menu.add_css_class("flat")
            menu.set_tooltip_text(_("Options for {name}").format(name=task.title))
            # Built on first use: menus for every row made long lists slow to show.
            menu.set_create_popup_func(
                lambda button: button.get_popover() or button.set_popover(_task_menu(task, on_task_action)))
            row.add_suffix(menu)
            row.set_activatable(True)
            menu_ref = menu.weak_ref()
            def open_row_menu(_row, ref=menu_ref):
                button = ref()
                if button is not None:
                    button.popup()
            row.connect("activated", open_row_menu)
            self._connect_row_clicks(row, check, menu, task, on_task_action)
        return row

    def _connect_row_clicks(self, row, check, menu, task: Task, on_task_action) -> None:
        # Wait for the desktop double-click interval before opening the popover,
        # otherwise it grabs the pointer before the second click reaches the row.
        pending: int | None = None
        check_ref = check.weak_ref()
        menu_ref = menu.weak_ref()
        gesture = Gtk.GestureClick(button=1)
        gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

        def cancel_pending(*_args):
            nonlocal pending
            if pending is not None:
                GLib.source_remove(pending)
                pending = None

        def is_control(widget, x, y):
            target = widget.pick(x, y, Gtk.PickFlags.DEFAULT)
            if target is None:
                return False
            return any(
                control is not None and (target == control or target.is_ancestor(control))
                for control in (check_ref(), menu_ref())
            )

        def pressed(controller, count, x, y):
            widget = controller.get_widget()
            if widget is None or is_control(widget, x, y):
                cancel_pending()
                return
            controller.set_state(Gtk.EventSequenceState.CLAIMED)
            cancel_pending()

        def released(controller, count, x, y):
            nonlocal pending
            widget = controller.get_widget()
            if widget is None or is_control(widget, x, y):
                return
            menu_button = menu_ref()
            if count == 2:
                if menu_button is not None:
                    menu_button.popdown()
                if task.pending != "unconfirmed":
                    on_task_action(task, "edit")
            elif count == 1:
                row_ref = widget.weak_ref()
                def open_menu():
                    nonlocal pending
                    pending = None
                    target_row = row_ref()
                    target_menu = menu_ref()
                    if target_row is not None and target_menu is not None and target_row.get_mapped():
                        target_menu.popup()
                    return GLib.SOURCE_REMOVE
                interval = widget.get_settings().get_property("gtk-double-click-time")
                pending = GLib.timeout_add(interval, open_menu)

        gesture.connect("pressed", pressed)
        gesture.connect("released", released)
        row.add_controller(gesture)
        row.connect("unrealize", cancel_pending)

    def restore_tasks(self) -> None:
        if self._sections is not None:
            self.show_sections(self._sections, self._sections_note)
            return
        self.show_tasks(self._tasks, empty_message=self._empty_message)

    def _set_completed_expanded(self, expanded: bool) -> None:
        self._completed_expanded = expanded
        if self._completed_expander.get_expanded() != expanded:
            self._completed_expander.set_expanded(expanded)

    def _on_completed_expanded_changed(
        self, row: Adw.ExpanderRow, _param
    ) -> None:
        self._completed_expanded = row.get_expanded()

    def _clear_rows(self) -> None:
        while row := self._list_box.get_row_at_index(0):
            self._list_box.remove(row)
        for row in self._completed_rows:
            self._completed_expander.remove(row)
        self._completed_rows.clear()
        while section := self._sections_box.get_first_child():
            self._sections_box.remove(section)
        self._sections_box.set_visible(False)

    def _submit_task(self, _widget: Gtk.Widget) -> None:
        title = self._entry.get_text().strip()
        if title:
            self._on_add_task(title)

    def _task_toggled(self, check: Gtk.CheckButton, task_id: str, task_list: TaskList | None) -> None:
        check.set_sensitive(False)
        self._on_toggle_task(task_id, check.get_active(), task_list)
