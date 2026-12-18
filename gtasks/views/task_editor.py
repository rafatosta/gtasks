"""Adaptive native editor for the task fields exposed by Google Tasks."""
from datetime import date, timedelta
from collections.abc import Callable

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gio, GLib, Gtk

from gtasks.i18n import _
from gtasks.models.task import Task
from gtasks.recurrence import RULES, labels
from gtasks.views.spellcheck import attach_entry_spellcheck, create_details_view


def create_task_editor(
    task: Task, on_save: Callable, settings: Gio.Settings | None = None
) -> Adw.Dialog:
    dialog = Adw.Dialog(title=_("Edit Task"), content_width=440, content_height=550)
    toolbar = Adw.ToolbarView()
    header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
    cancel = Gtk.Button(label=_("Cancel"))
    cancel.connect("clicked", lambda _button: dialog.close())
    header.pack_start(cancel)
    save = Gtk.Button(label=_("Save"))
    save.add_css_class("suggested-action")
    header.pack_end(save)
    toolbar.add_top_bar(header)

    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    for side in ("top", "bottom", "start", "end"):
        getattr(body, f"set_margin_{side}")(18)
    group = Adw.PreferencesGroup()
    title = Adw.EntryRow(title=_("Title"), text=task.title)
    attach_entry_spellcheck(title, settings)
    group.add(title)
    body.append(group)

    details_group = Adw.PreferencesGroup(
        title=_("Details"), description=_("Right-click to see suggestions and choose a language.")
    )
    notes = create_details_view(task.notes, settings)
    notes.set_sensitive(not task.assigned)
    if task.assigned:
        details_group.set_description(_("The details of this task are managed by Google."))
    notes_scroll = Gtk.ScrolledWindow(min_content_height=100)
    notes_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    notes_scroll.add_css_class("card")
    notes_scroll.set_child(notes)
    notes.update_property([Gtk.AccessibleProperty.LABEL], [_("Task Details")])
    details_group.add(notes_scroll)
    body.append(details_group)

    date_group = Adw.PreferencesGroup(title=_("Date"), description=_("The day scheduled for this task."))
    enabled = Adw.SwitchRow(title=_("Set a Date"), active=task.due is not None)
    date_group.add(enabled)
    calendar = Gtk.Calendar()
    calendar.set_show_day_names(True)
    if task.due:
        calendar.select_day(GLib.DateTime.new_from_iso8601(task.due + "T12:00:00Z", None))
    popover = Gtk.Popover()
    popover.set_child(calendar)
    date_button = Gtk.MenuButton(popover=popover, hexpand=True)
    date_button.set_sensitive(enabled.get_active())

    def update_date(*_args):
        date_button.set_label(calendar.get_date().format("%x"))

    calendar.connect("day-selected", update_date)
    update_date()
    enabled.connect("notify::active", lambda *_: date_button.set_sensitive(enabled.get_active()))
    dates = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    dates.set_margin_top(8)
    dates.append(date_button)
    for label, offset in ((_("Today"), 0), (_("Tomorrow"), 1)):
        button = Gtk.Button(label=label)
        def choose(_button, days=offset):
            day = date.today() + timedelta(days=days)
            calendar.select_day(GLib.DateTime.new_from_iso8601(day.isoformat() + "T12:00:00Z", None))
            enabled.set_active(True)
        button.connect("clicked", choose)
        dates.append(button)
    date_group.add(dates)
    repeat = None
    if not task.pending and not task.assigned and not task.parent and not task.completed:
        repeat = Adw.ComboRow(title=_("Repeat"), model=Gtk.StringList.new(labels()))
        repeat.set_selected(RULES.index(task.recurrence))
        date_group.add(repeat)
    body.append(date_group)

    error_label = Gtk.Label(wrap=True, xalign=0, visible=False)
    error_label.add_css_class("error")
    body.append(error_label)
    scroll = Gtk.ScrolledWindow(vexpand=True)
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_child(body)
    toolbar.set_content(scroll)
    dialog.set_child(toolbar)

    def validate(*_args):
        needs_date = repeat is not None and repeat.get_selected() > 0
        save.set_sensitive(bool(title.get_text().strip()) and (not needs_date or enabled.get_active()))
        if needs_date and not enabled.get_active():
            error_label.set_text(_("Set a date before repeating a task."))
            error_label.set_visible(True)
        else:
            error_label.set_visible(False)
    title.connect("changed", validate)
    enabled.connect("notify::active", validate)
    if repeat is not None:
        repeat.connect("notify::selected", validate)
    validate()

    def submit(_button):
        buffer = notes.get_buffer()
        text = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
        due = calendar.get_date().format("%Y-%m-%d") if enabled.get_active() else None
        toolbar.set_sensitive(False)
        dialog.set_can_close(False)
        def succeeded(_result):
            dialog.set_can_close(True)
            dialog.close()
        def failed(error):
            dialog.set_can_close(True)
            toolbar.set_sensitive(True)
            error_label.set_label(str(error) if isinstance(error, (ValueError, RuntimeError))
                                  else _("The task could not be saved. Try again."))
            error_label.set_visible(True)
        rule = RULES[repeat.get_selected()] if repeat is not None else None
        on_save(title.get_text(), None if task.assigned else text, due, rule, succeeded, failed)
    save.connect("clicked", submit)
    return dialog
