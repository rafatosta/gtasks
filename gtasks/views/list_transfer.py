import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gio, GLib, Gtk

from gtasks.i18n import _


def _create_dialog(title: str) -> Gtk.FileDialog:
    file_filter = Gtk.FileFilter(name=_("GTasks Lists"))
    file_filter.add_suffix("json")
    filters = Gio.ListStore.new(Gtk.FileFilter)
    filters.append(file_filter)
    return Gtk.FileDialog(title=title, filters=filters, default_filter=file_filter)


def _finish(callback, on_error):
    def finished(dialog, result, finish) -> None:
        try:
            file = finish(dialog, result)
        except GLib.Error as error:
            if not error.matches(Gtk.DialogError.quark(), Gtk.DialogError.DISMISSED):
                on_error(_("The file dialog could not be opened."))
            return
        callback(file)
    return finished


def choose_export_file(parent, name: str, on_chosen, on_error) -> None:
    dialog = _create_dialog(_("Export List"))
    # File names are limited to 255 bytes and cannot contain a slash.
    dialog.set_initial_name(name.replace("/", "-").lstrip(".")[:60] + ".json")
    finished = _finish(on_chosen, on_error)
    dialog.save(parent, None, lambda source, result: finished(
        source, result, Gtk.FileDialog.save_finish))


def choose_import_file(parent, on_chosen, on_error) -> None:
    dialog = _create_dialog(_("Import List"))
    finished = _finish(on_chosen, on_error)
    dialog.open(parent, None, lambda source, result: finished(
        source, result, Gtk.FileDialog.open_finish))


def read_file(file: Gio.File) -> bytes:
    try:
        return file.load_contents(None)[1]
    except GLib.Error as error:
        raise RuntimeError(_("The file could not be read.")) from error


def write_file(file: Gio.File, content: bytes) -> None:
    try:
        file.replace_contents(content, None, False, Gio.FileCreateFlags.NONE, None)
    except GLib.Error as error:
        raise RuntimeError(_("The file could not be saved.")) from error
