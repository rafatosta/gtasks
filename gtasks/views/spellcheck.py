"""Native, offline spelling for multiline and single-line text inputs."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("GtkSource", "5")
gi.require_version("Spelling", "1")
from gi.repository import Gio, GLib, Gtk, GtkSource, Pango, Spelling


def _create_adapter(buffer, settings):
    Spelling.init()
    provider = Spelling.Provider.get_default()
    requested = settings.get_string("spelling-language") if settings else "pt_BR"
    def supported(code):
        return bool(code) and provider.supports_language(code)
    fallback = provider.get_default_code()
    language = requested if supported(requested) else fallback if supported(fallback) else None
    checker = Spelling.Checker.new(provider, language)
    adapter = Spelling.TextBufferAdapter.new(buffer, checker)
    if settings is not None:
        settings.bind("spell-check-enabled", adapter, "enabled", Gio.SettingsBindFlags.DEFAULT)
        # libspelling can normalize an unavailable dictionary to None. Never
        # write that nullable property back to a non-null GSettings string.
        settings.bind("spelling-language", adapter, "language", Gio.SettingsBindFlags.GET)
        if language and not supported(adapter.get_language()):
            adapter.set_language(language)
        def remember_language(adapter_obj, _param):
            code = adapter_obj.get_language()
            if supported(code):
                settings.set_string("spelling-language", code)
        adapter.connect("notify::language", remember_language)
    else:
        adapter.set_enabled(True)
    return adapter


def create_details_view(text: str, settings: Gio.Settings | None = None) -> Gtk.TextView:
    Spelling.init()
    buffer = GtkSource.Buffer()
    buffer.set_highlight_syntax(False)
    buffer.set_text(text)
    view = Gtk.TextView(buffer=buffer, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                        top_margin=12, bottom_margin=12,
                        left_margin=12, right_margin=12)
    view.add_css_class("inline")
    adapter = _create_adapter(buffer, settings)
    view.insert_action_group("spelling", adapter)
    view.set_extra_menu(adapter.get_menu_model())

    # In libspelling 0.4, context-click does not move the text cursor by itself.
    # Match the library's example so suggestions belong to the clicked word.
    gesture = Gtk.GestureClick(button=0)
    gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    def context_pressed(controller, count, x, y):
        event = controller.get_current_event()
        if count != 1 or event is None or not event.triggers_context_menu():
            return
        target = controller.get_widget()
        if target is None:
            return
        buf = target.get_buffer()
        if not buf.get_has_selection():
            bx, by = target.window_to_buffer_coords(Gtk.TextWindowType.WIDGET, int(x), int(y))
            _found, iterator = target.get_iter_at_location(bx, by)
            buf.place_cursor(iterator)
        spelling_adapter = getattr(target, "_spelling_adapter", None)
        if spelling_adapter is not None:
            spelling_adapter.update_corrections()
    gesture.connect("pressed", context_pressed)
    view.add_controller(gesture)
    # Retain the adapter for the buffer's lifetime, including asynchronous checks.
    view._spelling_adapter = adapter
    return view


def attach_entry_spellcheck(editable, settings: Gio.Settings | None = None) -> None:
    """Bridge a native GtkEditable to libspelling without replacing its widget.

    The source buffer provides asynchronous checking and the standard correction
    menu. Its spelling tags become Pango attributes on the original text input.
    """
    text_widget = editable
    while not isinstance(text_widget, Gtk.Text):
        text_widget = text_widget.get_delegate()
        if text_widget is None:
            raise TypeError("The editable must delegate to Gtk.Text")
    buffer = GtkSource.Buffer()
    buffer.set_highlight_syntax(False)
    buffer.set_text(editable.get_text())
    adapter = _create_adapter(buffer, settings)
    original_attributes = text_widget.get_attributes()
    if original_attributes is not None:
        original_attributes = original_attributes.copy()
    original_menu = text_widget.get_extra_menu()
    menu = Gio.Menu()
    if original_menu is not None:
        menu.append_section(None, original_menu)
    menu.append_section(None, adapter.get_menu_model())
    text_widget.insert_action_group("spelling", adapter)
    text_widget.set_extra_menu(menu)
    updating = False
    action_depth = 0
    paint_pending = None
    editable_ref = editable.weak_ref()
    text_ref = text_widget.weak_ref()
    buffer_ref = buffer.weak_ref()
    adapter_ref = adapter.weak_ref()

    def paint():
        nonlocal paint_pending
        paint_pending = None
        ed = editable_ref()
        tw = text_ref()
        buf = buffer_ref()
        adp = adapter_ref()
        if ed is None or tw is None or buf is None or adp is None:
            return GLib.SOURCE_REMOVE
        attributes = original_attributes.copy() if original_attributes else Pango.AttrList()
        value = ed.get_text()
        if adp.get_enabled():
            iterator = buf.get_start_iter()
            tag = adp.get_tag()
            while not iterator.is_end():
                start = iterator.get_offset()
                marked = iterator.has_tag(tag)
                if not iterator.forward_to_tag_toggle(tag):
                    iterator = buf.get_end_iter()
                if marked:
                    underline = Pango.attr_underline_new(Pango.Underline.ERROR)
                    first = len(value[:start].encode("utf-8"))
                    last = len(value[:iterator.get_offset()].encode("utf-8"))
                    underline.start_index = first
                    underline.end_index = last
                    attributes.insert(underline)
                    color = tag.get_property("underline-rgba")
                    if color is not None:
                        ink = Pango.attr_underline_color_new(
                            int(color.red * 65535), int(color.green * 65535), int(color.blue * 65535)
                        )
                        ink.start_index, ink.end_index = first, last
                        attributes.insert(ink)
        # EntryRow also styles its title; only decorate the Gtk.Text delegate.
        tw.set_attributes(attributes)
        return GLib.SOURCE_REMOVE

    def queue_paint(*_args):
        nonlocal paint_pending
        if paint_pending is None:
            paint_pending = GLib.idle_add(paint)

    def sync_cursor(*_args):
        if updating:
            return
        ed = editable_ref()
        buf = buffer_ref()
        if ed is None or buf is None:
            return
        position = max(0, ed.get_position())
        bounds = ed.get_selection_bounds()
        selected = bool(bounds)
        start, end = bounds if selected else (position, position)
        bound = start if position == end else end
        buf.select_range(buf.get_iter_at_offset(position),
                         buf.get_iter_at_offset(bound if selected else position))

    def from_entry(*_args):
        nonlocal updating
        if updating:
            return
        ed = editable_ref()
        buf = buffer_ref()
        if ed is None or buf is None:
            return
        updating = True
        buf.delete(*buf.get_bounds())
        buf.insert(buf.get_start_iter(), ed.get_text())
        updating = False
        sync_cursor()
        queue_paint()

    def from_buffer(*_args):
        nonlocal updating
        if updating or action_depth:
            return
        ed = editable_ref()
        buf = buffer_ref()
        if ed is None or buf is None:
            return
        new = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        old = ed.get_text()
        if new == old:
            return
        # Replace only the affected range, preserving the native editable and
        # its selection/clipboard behavior instead of rebuilding the control.
        start = 0
        while start < min(len(old), len(new)) and old[start] == new[start]:
            start += 1
        end = 0
        while end < min(len(old), len(new)) - start and old[-end - 1] == new[-end - 1]:
            end += 1
        cursor = buf.get_iter_at_mark(buf.get_insert()).get_offset()
        updating = True
        ed.delete_text(start, len(old) - end)
        ed.insert_text(new[start:len(new) - end if end else None], start)
        ed.set_position(cursor)
        updating = False
        # Entry max-length can reject an expanded suggestion. Keep both texts
        # identical so later corrections never use stale character offsets.
        if ed.get_text() != new:
            from_entry()
        queue_paint()

    def begin_action(*_args):
        nonlocal action_depth
        action_depth += 1

    def end_action(*_args):
        nonlocal action_depth
        action_depth -= 1
        from_buffer()

    editable.connect("changed", from_entry)
    editable.connect("notify::cursor-position", sync_cursor)
    editable.connect("notify::selection-bound", sync_cursor)
    buffer.connect("changed", from_buffer)
    buffer.connect("begin-user-action", begin_action)
    buffer.connect("end-user-action", end_action)
    buffer.connect_after("apply-tag", queue_paint)
    buffer.connect_after("remove-tag", queue_paint)
    adapter.connect("notify::enabled", queue_paint)

    gesture = Gtk.GestureClick(button=0)
    gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    def context_pressed(controller, count, x, _y):
        event = controller.get_current_event()
        if count != 1 or event is None or not event.triggers_context_menu():
            return
        ed = editable_ref()
        tw = text_ref()
        adp = adapter_ref()
        if ed is None or tw is None or adp is None:
            return
        if not ed.get_selection_bounds():
            position = min(range(len(ed.get_text()) + 1), key=lambda offset:
                           abs(tw.compute_cursor_extents(offset).strong.get_x() - x))
            ed.set_position(position)
        sync_cursor()
        adp.update_corrections()
    gesture.connect("pressed", context_pressed)
    text_widget.add_controller(gesture)
    def unmapped(*_args):
        nonlocal paint_pending
        if paint_pending is not None:
            GLib.source_remove(paint_pending)
            paint_pending = None
    editable.connect("unrealize", unmapped)
    editable._spelling_adapter = adapter
    editable._spelling_buffer = buffer
    sync_cursor()
    queue_paint()
