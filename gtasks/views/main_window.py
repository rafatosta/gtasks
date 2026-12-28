from datetime import date

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk

from gtasks.i18n import _
from gtasks.controllers.task_controller import TaskController
from gtasks.presentation import (
    move_destinations, operation_error, sections_by_date, sections_by_list, task_clipboard_text,
)
from gtasks.models.task import Task
from gtasks.models.task_list import TaskList
from gtasks.views.list_sidebar import ListSidebar
from gtasks.views.list_transfer import (
    choose_export_file, choose_import_file, read_file, write_file,
)
from gtasks.views.task_panel import TaskPanel
from gtasks.views.task_editor import create_task_editor
from gtasks.views.spellcheck import attach_entry_spellcheck


class MainWindow(Adw.ApplicationWindow):
    """Composes the sidebar and task panel, connecting them to the controller."""

    def __init__(
        self,
        application: Adw.Application,
        controller: TaskController,
        settings: Gio.Settings,
    ) -> None:
        super().__init__(application=application, title="GTasks")
        self._controller = controller
        self._settings = settings
        self._sync_timer: int | None = None
        self._restore_pending = settings.get_boolean("restore-last-list")
        self._interval_handler = settings.connect(
            "changed::sync-interval", self._on_interval_changed
        )
        self._completed_handler = settings.connect(
            "changed::show-completed", lambda *_: self._refresh_tasks()
        )
        self._closed = False
        self._accounts_generation = 0
        self._auto_sync_run = False
        self.set_default_size(900, 560)
        self.connect("close-request", self._on_close)
        close_action = Gio.SimpleAction.new("close", None)
        close_action.connect("activate", self._close_current)
        self.add_action(close_action)
        refresh_action = Gio.SimpleAction.new("refresh", None)
        refresh_action.connect("activate", lambda *_: self._refresh_google(force=True))
        self.add_action(refresh_action)
        self._export_action = Gio.SimpleAction.new("export-lists", None)
        self._export_action.connect("activate", lambda *_: self._choose_export_file())
        self.add_action(self._export_action)
        import_action = Gio.SimpleAction.new("import-lists", None)
        import_action.connect("activate", lambda *_: self._choose_import_file())
        self.add_action(import_action)

        self._show_all = (settings.get_boolean("restore-last-list")
                          and settings.get_boolean("show-all-tasks"))
        self._accounts: dict[str, str] = {}
        self._view_action = Gio.SimpleAction.new_stateful(
            "task-view", GLib.VariantType.new("s"), GLib.Variant("s", self._view_name())
        )
        self._view_action.connect("activate", self._on_view_activated)
        self.add_action(self._view_action)

        # Breakpoints require an explicit minimum size; support phone-sized widths.
        self.set_size_request(360, 294)
        sidebar_toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()

        main_menu = Gio.Menu()
        main_menu.append(_("Preferences"), "app.preferences")
        main_menu.append(_("Keyboard Shortcuts"), "app.shortcuts")
        main_menu.append(_("About GTasks"), "app.about")
        main_menu.append(_("Quit"), "app.quit")
        menu_button = Gtk.MenuButton(icon_name="open-menu-symbolic")
        menu_button.set_tooltip_text(_("Main Menu (F10)"))
        menu_button.set_primary(True)
        menu_button.set_menu_model(main_menu)
        header.pack_start(menu_button)
        refresh_button = Gtk.Button(icon_name="view-refresh-symbolic")
        refresh_button.set_tooltip_text(_("Refresh Lists and Tasks"))
        refresh_button.set_action_name("win.refresh")
        header.pack_end(refresh_button)
        sidebar_toolbar.add_top_bar(header)

        self._sidebar = ListSidebar(
            on_create_list=self._show_create_list_dialog,
            on_select_list=self._select_list,
            on_edit_list=self._show_edit_list_dialog,
            on_delete_list=self._show_delete_list_dialog,
            on_select_all=self._select_all_tasks,
        )
        self._task_panel = TaskPanel(
            on_add_task=self._add_task,
            on_toggle_task=self._toggle_task,
            on_task_action=self._task_action,
            settings=self._settings,
        )

        sidebar_toolbar.set_content(self._sidebar)
        sidebar_page = Adw.NavigationPage.new(sidebar_toolbar, _("Lists"))
        sidebar_page.add_css_class("sidebar")

        content_toolbar = Adw.ToolbarView()
        content_header = Adw.HeaderBar()
        self._content_title = Adw.WindowTitle(title="GTasks")
        content_header.set_title_widget(self._content_title)
        view_menu = Gio.Menu()
        for label, view in ((_("One List"), "one-list"),
                            (_("All Tasks by List"), "by-list"),
                            (_("All Tasks by Date"), "by-date")):
            view_menu.append(label, f"win.task-view::{view}")
        view_button = Gtk.MenuButton(icon_name="view-sort-descending-symbolic", menu_model=view_menu)
        view_button.set_tooltip_text(_("Choose Which Tasks to Show"))
        content_header.pack_end(view_button)
        content_toolbar.add_top_bar(content_header)
        clamp = Adw.Clamp(maximum_size=720, tightening_threshold=480)
        clamp.set_child(self._task_panel)
        content_toolbar.set_content(clamp)
        self._content_page = Adw.NavigationPage.new(content_toolbar, _("Tasks"))

        self._split_view = Adw.NavigationSplitView(
            min_sidebar_width=260, max_sidebar_width=320,
            sidebar_width_fraction=0.3,
        )
        self._split_view.set_sidebar(sidebar_page)
        self._split_view.set_content(self._content_page)
        breakpoint = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 660sp"))
        breakpoint.add_setter(self._split_view, "collapsed", True)
        self.add_breakpoint(breakpoint)

        self._toast_overlay = Adw.ToastOverlay()
        self._toast_overlay.set_child(self._split_view)
        self.set_content(self._toast_overlay)

        if self._show_all:
            self._split_view.set_show_content(True)
        self._refresh_lists()
        self._refresh_google()
        self._configure_auto_sync()

    def _close_current(self, _action, _parameter) -> None:
        dialog = self.get_visible_dialog()
        if dialog is not None:
            dialog.close()
        else:
            self.close()

    def _on_close(self, _window: Adw.ApplicationWindow) -> bool:
        if self._closed:
            return False
        self._closed = True
        if self._sync_timer is not None:
            GLib.source_remove(self._sync_timer)
            self._sync_timer = None
        self._settings.disconnect(self._interval_handler)
        self._settings.disconnect(self._completed_handler)
        self._controller.close()
        return False

    def _on_interval_changed(self, _settings: Gio.Settings, _key: str) -> None:
        self._configure_auto_sync()

    def _configure_auto_sync(self) -> None:
        if self._sync_timer is not None:
            GLib.source_remove(self._sync_timer)
            self._sync_timer = None
        interval = self._settings.get_int("sync-interval")
        if interval > 0:
            self._sync_timer = GLib.timeout_add_seconds(
                interval * 60, self._periodic_sync
            )

    def _periodic_sync(self) -> bool:
        if self._closed:
            return GLib.SOURCE_REMOVE
        self._auto_sync_run = True
        self._refresh_google()
        return GLib.SOURCE_CONTINUE

    def _try_restore_selection(self) -> None:
        if not self._restore_pending:
            return
        source = self._settings.get_string("last-source")
        list_id = self._settings.get_string("last-list-id")
        if not source or not list_id:
            self._restore_pending = False
            return
        if any(
            item.source == source and item.id == list_id
            for item in self._controller.get_lists()
        ):
            self._controller.select_list(list_id, source)
            self._split_view.set_show_content(True)
            self._restore_pending = False

    def _remember_selection(self) -> None:
        selected = self._controller.selected_list
        if selected is None:
            return
        self._restore_pending = False
        self._settings.set_string("last-source", selected.source)
        self._settings.set_string("last-list-id", selected.id)

    def _request(self, submit, callback, message: str, on_error=None) -> None:
        if self._closed:
            return
        self._sidebar.set_status(message)

        def succeeded(result) -> None:
            if not self._closed:
                self._sidebar.set_status("")
                callback(result)

        def failed(error: Exception) -> None:
            if self._closed:
                return
            if on_error is not None:
                on_error()
            self._show_error(operation_error(error))

        submit(succeeded, failed)

    def _show_error(self, message: str) -> None:
        self._sidebar.set_status(message)
        self._toast_overlay.add_toast(Adw.Toast.new(message))

    def _refresh_google(
        self, _button: Gtk.Button | None = None, *, force: bool = False
    ) -> None:
        if _button is not None or force:
            self._auto_sync_run = True
        self._accounts_generation += 1
        generation = self._accounts_generation

        def found(accounts: list[tuple[str, str]]) -> None:
            if generation != self._accounts_generation:
                return
            force_sync = self._auto_sync_run
            self._auto_sync_run = False
            self._accounts = dict(accounts)
            self._sidebar.set_accounts(accounts, native_available=self._controller.native_login_available())
            self._refresh_lists()
            if self._settings.get_boolean("sync-on-startup") or force_sync:
                for source, _identity in accounts:
                    self._sync_account(source)

        self._request(
            self._controller.discover_remote_async,
            found,
            _("Looking for Google accounts…"),
        )

    def _sync_account(self, source: str) -> None:
        def progress(updated_list) -> None:
            if updated_list is None:
                # Refresh the index as soon as it arrives; tasks follow in the background.
                self._refresh_lists()
            elif not self._show_all and self._controller.selected_list == updated_list:
                self._refresh_tasks()

        def completed() -> None:
            self._sidebar.set_status("")
            if self._show_all:
                # Every list at once: refresh when the account is done, not list by list.
                self._refresh_tasks(force=False)
                return
            selected = self._controller.selected_list
            if selected is not None and selected.source == source:
                self._refresh_tasks()

        def failed(error: Exception) -> None:
            self._show_error(
                str(error) if isinstance(error, RuntimeError)
                else _("The account could not be synchronized.")
            )
            if self._show_all:
                self._refresh_tasks(force=False)
                return
            selected = self._controller.selected_list
            if selected is not None and selected.source == source:
                if self._controller.cached_tasks(selected) is None:
                    self._task_panel.show_message(_("Offline with no cached tasks."))
                else:
                    self._refresh_tasks()

        self._controller.sync_account_async(source, progress, completed, failed)

    def _show_create_list_dialog(self, source: str) -> None:
        dialog = Adw.AlertDialog.new(_("New List"), _("Choose a name for the list."))
        entry = Gtk.Entry(text=_("New List"))
        attach_entry_spellcheck(entry, self._settings)
        entry.select_region(0, -1)
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("create", _("Create"))
        dialog.set_response_appearance("create", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("create")
        dialog.set_close_response("cancel")
        dialog_ref = dialog.weak_ref()
        entry_ref = entry.weak_ref()
        entry.connect("changed", lambda widget: (d := dialog_ref()) and d.set_response_enabled(
            "create", bool(widget.get_text().strip())
        ))
        def responded(dlg, response):
            widget = entry_ref()
            if widget is not None:
                self._create_list(dlg, response, widget, source)
        dialog.connect("response", responded)
        dialog.present(self)

    def _create_list(
        self, _dialog: Adw.AlertDialog, response: str, entry: Gtk.Entry, source: str
    ) -> None:
        if response != "create" or not entry.get_text().strip():
            return
        name = entry.get_text()
        self._request(
            lambda success, error: self._controller.create_list_async(
                name, source, success, error
            ),
            lambda _created: self._after_create_list(),
            _("Creating list…"),
        )

    def _show_edit_list_dialog(self, task_list: TaskList) -> None:
        dialog = Adw.AlertDialog.new(_("Edit List"), _("Change the name of the list."))
        entry = Gtk.Entry(text=task_list.name)
        attach_entry_spellcheck(entry, self._settings)
        entry.select_region(0, -1)
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("save", _("Save"))
        dialog.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("save")
        dialog.set_close_response("cancel")
        dialog.set_response_enabled("save", bool(entry.get_text().strip()))
        dialog_ref = dialog.weak_ref()
        entry_ref = entry.weak_ref()
        entry.connect("changed", lambda widget: (d := dialog_ref()) and d.set_response_enabled(
            "save", bool(widget.get_text().strip())
        ))

        def responded(_dialog, response):
            widget = entry_ref()
            if response == "save" and widget is not None:
                self._request(
                    lambda success, error: self._controller.rename_list_async(
                        task_list, widget.get_text(), success, error
                    ),
                    lambda _updated: self._refresh_lists(),
                    _("Saving list…"),
                )

        dialog.connect("response", responded)
        dialog.present(self)

    def _show_delete_list_dialog(self, task_list: TaskList) -> None:
        dialog = Adw.AlertDialog.new(
            _("Delete List?"),
            _("The list “{name}” and all its tasks will be deleted. This cannot be undone.").format(name=task_list.name),
        )
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("delete", _("Delete"))
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def deleted(_result):
            if (self._settings.get_string("last-source") == task_list.source
                    and self._settings.get_string("last-list-id") == task_list.id):
                self._settings.set_string("last-source", "")
                self._settings.set_string("last-list-id", "")
                self._restore_pending = False
            self._refresh_lists()

        def responded(_dialog, response):
            if response == "delete":
                self._request(
                    lambda success, error: self._controller.delete_list_async(
                        task_list, success, error
                    ),
                    deleted,
                    _("Deleting list…"),
                )

        dialog.connect("response", responded)
        dialog.present(self)

    def _choose_export_file(self) -> None:
        choose_export_file(self, self._export_lists, self._show_error)

    def _export_lists(self, file: Gio.File) -> None:
        self._request(
            lambda success, error: self._controller.export_lists_async(
                lambda content: write_file(file, content), success, error
            ),
            lambda _result: self._toast_overlay.add_toast(
                Adw.Toast.new(_("Lists exported. The file is not encrypted."))
            ),
            _("Exporting lists…"),
        )

    def _choose_import_file(self) -> None:
        choose_import_file(self, self._import_lists, self._show_error)

    def _import_lists(self, file: Gio.File) -> None:
        def imported(lists) -> None:
            if lists:
                self._after_create_list()
            message = _("Lists imported") if lists else _("Everything in this file is already here.")
            self._toast_overlay.add_toast(Adw.Toast.new(message))

        self._request(
            lambda success, error: self._controller.import_lists_async(
                lambda: read_file(file), success, error
            ),
            imported,
            _("Importing lists…"),
        )

    def _after_create_list(self) -> None:
        self._set_show_all(False)
        self._remember_selection()
        self._refresh_lists()
        self._split_view.set_show_content(True)

    def _view_name(self) -> str:
        return self._settings.get_string("all-tasks-order") if self._show_all else "one-list"

    def _set_show_all(self, show_all: bool) -> None:
        self._show_all = show_all
        self._settings.set_boolean("show-all-tasks", show_all)
        self._view_action.set_state(GLib.Variant("s", self._view_name()))

    def _select_all_tasks(self) -> None:
        if not self._show_all:
            self._set_show_all(True)
            self._refresh_tasks()
        self._split_view.set_show_content(True)

    def _on_view_activated(self, _action: Gio.SimpleAction, parameter: GLib.Variant) -> None:
        view = parameter.get_string()
        if view == self._view_name():
            return
        if view == "one-list":
            lists = self._controller.get_lists()
            if self._controller.selected_list is None and lists:
                self._controller.select_list(lists[0].id, lists[0].source)
            self._remember_selection()
        else:
            self._settings.set_string("all-tasks-order", view)
        self._set_show_all(view != "one-list")
        self._refresh_lists()

    def _select_list(self, source: str, list_id: str) -> None:
        self._set_show_all(False)
        self._controller.select_list(list_id, source)
        self._remember_selection()
        self._refresh_tasks()
        self._split_view.set_show_content(True)

    def _refresh_lists(self) -> None:
        self._export_action.set_enabled(
            any(item.source == "local" for item in self._controller.get_lists())
        )
        self._try_restore_selection()
        self._sidebar.set_lists(
            self._controller.get_lists(),
            None if self._show_all else self._controller.selected_list,
            all_selected=self._show_all,
        )
        self._refresh_tasks(force=False)

    def _add_task(self, title: str) -> None:
        selected = self._controller.selected_list
        if selected is None:
            return
        self._task_panel.set_input_enabled(False)

        def created(_task: Task) -> None:
            if self._controller.selected_list == selected:
                self._task_panel.clear_entry()
                self._refresh_tasks()

        def failed() -> None:
            self._task_panel.set_input_enabled(
                self._controller.selected_list is not None
            )

        self._request(
            lambda success, error: self._controller.create_task_async(
                selected, title, success, error
            ),
            created,
            _("Saving task…"),
            on_error=failed,
        )

    def _task_action(self, task: Task, action: str, task_list: TaskList | None = None) -> None:
        selected = task_list or self._controller.selected_list
        if selected is None or selected.id != task.list_id:
            return
        if action == "copy":
            self.get_clipboard().set(task_clipboard_text(task.title, task.notes))
        elif action == "edit":
            def save(title, notes, due, recurrence, success, error):
                def saved(updated):
                    self._refresh_tasks()
                    success(updated)
                self._controller.update_task_async(
                    selected, task.id, title, notes, due, saved, error, recurrence=recurrence
                )
            create_task_editor(task, save, self._settings).present(self)
        elif action == "delete":
            description = _("The task “{title}” and its subtasks will be deleted.").format(title=task.title)
            if task.assigned:
                description += " " + _("This also deletes the task in the original Google document or space.")
            dialog = Adw.AlertDialog.new(_("Delete Task?"), description)
            dialog.add_response("cancel", _("Cancel"))
            dialog.add_response("delete", _("Delete"))
            dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.set_default_response("cancel")
            dialog.set_close_response("cancel")
            def delete(_dialog, response):
                if response == "delete":
                    self._request(
                        lambda success, error: self._controller.delete_task_async(
                            selected, task.id, success, error
                        ), lambda _result: self._refresh_tasks(), _("Deleting task…"),
                    )
            dialog.connect("response", delete)
            dialog.present(self)
        elif action == "subtask":
            dialog = Adw.AlertDialog.new(_("Add Subtask"), _("In “{title}”.").format(title=task.title))
            entry = Gtk.Entry(placeholder_text=_("Subtask Title"), activates_default=True)
            attach_entry_spellcheck(entry, self._settings)
            entry.set_max_length(1024)
            dialog.set_extra_child(entry)
            dialog.add_response("cancel", _("Cancel"))
            dialog.add_response("create", _("Add"))
            dialog.set_response_appearance("create", Adw.ResponseAppearance.SUGGESTED)
            dialog.set_default_response("create")
            dialog.set_close_response("cancel")
            dialog.set_response_enabled("create", False)
            dialog_ref = dialog.weak_ref()
            entry_ref = entry.weak_ref()
            entry.connect("changed", lambda widget: (d := dialog_ref()) and d.set_response_enabled(
                "create", bool(widget.get_text().strip())
            ))
            def create(_dialog, response):
                widget = entry_ref()
                if response == "create" and widget is not None:
                    self._request(
                        lambda success, error: self._controller.create_subtask_async(
                            selected, task.id, widget.get_text(), success, error
                        ), lambda _result: self._refresh_tasks(), _("Creating subtask…"),
                    )
            dialog.connect("response", create)
            dialog.present(self)
        elif action == "reparent":
            parents = [item for item in self._controller.cached_tasks(selected) or []
                       if not item.parent and not item.assigned and not item.pending]
            if not parents:
                self._show_error(_("Choose a synchronized top-level task."))
                return
            dialog = Adw.AlertDialog.new(_("Choose a Parent Task"), None)
            group = Adw.PreferencesGroup()
            choice = Adw.ComboRow(title=_("Tasks"), model=Gtk.StringList.new([item.title for item in parents]))
            group.add(choice)
            dialog.set_extra_child(group)
            dialog.add_response("cancel", _("Cancel"))
            dialog.add_response("save", _("Save"))
            dialog.set_close_response("cancel")

            choice_ref = choice.weak_ref()

            def reparent(_dialog, response):
                combo = choice_ref()
                if response == "save" and combo is not None:
                    self._request(
                        lambda success, error: self._controller.reparent_draft_async(
                            selected, task.id, parents[combo.get_selected()].id, success, error
                        ), lambda _result: self._refresh_tasks(), _("Updating task…"),
                    )
            dialog.connect("response", reparent)
            dialog.present(self)
        elif action == "promote":
            self._request(
                lambda success, error: self._controller.promote_draft_async(
                    selected, task.id, success, error
                ), lambda _result: self._refresh_tasks(), _("Updating task…"),
            )
        elif action == "move":
            lists = move_destinations(self._controller.get_lists(), selected)
            if not lists:
                self._show_error(_("Create another list in this account or on this device to move the task."))
                return
            dialog = Adw.AlertDialog.new(_("Move Task"), _("Choose a list from the same account or device."))
            group = Adw.PreferencesGroup()
            choice = Adw.ComboRow(title=_("List"), model=Gtk.StringList.new([item.name for item in lists]))
            group.add(choice)
            dialog.set_extra_child(group)
            dialog.add_response("cancel", _("Cancel"))
            dialog.add_response("move", _("Move"))
            dialog.set_response_appearance("move", Adw.ResponseAppearance.SUGGESTED)
            dialog.set_default_response("move")
            dialog.set_close_response("cancel")
            choice_ref = choice.weak_ref()
            def move(_dialog, response):
                combo = choice_ref()
                if response == "move" and combo is not None:
                    self._request(
                        lambda success, error: self._controller.move_task_async(
                            selected, task.id, lists[combo.get_selected()], success, error
                        ), lambda _result: self._refresh_tasks(), _("Moving task…"),
                    )
            dialog.connect("response", move)
            dialog.present(self)

    def _toggle_task(
        self, task_id: str, completed: bool, task_list: TaskList | None = None
    ) -> None:
        selected = task_list or self._controller.selected_list
        if selected is None:
            return

        def failed() -> None:
            if self._show_all or self._controller.selected_list == selected:
                self._task_panel.restore_tasks()

        def succeeded(_task: Task) -> None:
            self._refresh_tasks()
            if completed and _task.recurrence:
                self._toast_overlay.add_toast(Adw.Toast.new(_("Next occurrence scheduled")))
            elif completed:
                toast = Adw.Toast.new(_("Task completed"))
                toast.set_button_label(_("Undo"))
                toast.connect(
                    "button-clicked",
                    lambda _toast: self._request(
                        lambda success, error: self._controller.set_completed_async(
                            selected, task_id, False, success, error
                        ),
                        lambda _task: self._refresh_tasks(),
                        _("Updating task…"),
                    ),
                )
                self._toast_overlay.add_toast(toast)

        self._request(
            lambda success, error: self._controller.set_completed_async(
                selected, task_id, completed, success, error
            ),
            succeeded,
            _("Updating task…"),
            on_error=failed,
        )

    def _refresh_all_tasks(self, force: bool) -> None:
        title = _("All Tasks")
        by_date = self._settings.get_string("all-tasks-order") == "by-date"
        self._content_page.set_title(title)
        self._content_title.set_title(title)
        self._content_title.set_subtitle(_("By Date") if by_date else _("By List"))
        self._task_panel.hide_input()
        lists = self._controller.get_lists()
        if not lists:
            self._task_panel.show_message(_("Create a List to Get Started"))
            return
        cached = [(item, self._controller.cached_tasks(item)) for item in lists]
        snapshots = [(item, tasks) for item, tasks in cached if tasks is not None]
        missing = [item for item, tasks in cached if tasks is None]
        origins = {"local": _("On This Device"), **self._accounts}
        sections = (sections_by_date(snapshots, origins, date.today()) if by_date
                    else sections_by_list(snapshots, origins))
        note = ""
        if any(self._controller.is_syncing(item.source) for item in missing):
            note = _("Synchronizing tasks…")
        elif missing:
            note = _("Some lists have no local copy yet. Refresh to synchronize.")
        if sections:
            self._task_panel.show_sections(sections, note, force=force)
        else:
            self._task_panel.show_message(note or _("No Pending Tasks"))

    def _refresh_tasks(self, *, force: bool = True) -> None:
        if self._show_all:
            self._refresh_all_tasks(force)
            return
        selected = self._controller.selected_list
        self._task_panel.set_list(selected)
        title = selected.name if selected else _("Tasks")
        self._content_page.set_title(title)
        self._content_title.set_title(title)
        self._content_title.set_subtitle(
            _("On This Device") if selected and selected.source == "local"
            else "Google Tasks" if selected else ""
        )
        if selected is None:
            self._split_view.set_show_content(False)
            self._task_panel.show_message(
                _("Select a List to View Tasks")
                if self._controller.get_lists() else _("Create a List to Get Started")
            )
            return

        # The remote cache is read immediately; selecting a list causes no HTTP call.
        cached = self._controller.cached_tasks(selected)
        if cached is not None:
            if self._settings.get_boolean("show-completed"):
                self._task_panel.show_tasks(cached)
            else:
                self._task_panel.show_tasks(
                    [task for task in cached if not task.completed],
                    empty_message=_("No Pending Tasks"),
                )
        elif self._controller.is_syncing(selected.source):
            self._task_panel.show_message(_("Synchronizing tasks…"))
        else:
            self._task_panel.show_message(
                _("No local copy is available. Refresh to synchronize.")
            )
