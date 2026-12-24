"""Kirigami frontend using the same repositories and asynchronous controller as GTK."""
import os
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import (QAbstractListModel, QModelIndex, QObject, Property, Signal, Slot, Qt,
                            QUrl, QTimer)
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQuick import QQuickTextDocument
from PySide6.QtWidgets import QApplication, QStyleFactory
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtCore import QLibraryInfo, QStandardPaths
from PySide6.QtQml import QQmlApplicationEngine

from gtasks.core import APP_ID, VERSION, create_controller, create_settings
from gtasks.i18n import _
from gtasks.launcher import ApplicationIdentity, request_restart
from gtasks.preferences import change_interface
from gtasks_qt.localization import Localizer
from gtasks_qt.spelling import Spelling, SpellingHighlighter
from gtasks.recurrence import labels
from gtasks.presentation import operation_error, partition_tasks, task_clipboard_text, task_subtitle
import shiboken6


# Row that heads the completed tasks. It has the fields that every delegate reads.
COMPLETED_HEADER = dict(id="completed-header", header=True, title="", subtitle="", description="",
                        depth=0, completed=False, pending="", recurrence="", parent="", assigned=False)


class TaskModel(QAbstractListModel):
    """Visible task rows. Updates touch only the rows that changed.

    A JavaScript array as the ListView model rebuilt every delegate on each refresh,
    and QML kept the discarded copies, so memory kept growing while syncing.
    """
    ROLE = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def roleNames(self):
        # The delegates keep reading "modelData", as they did with the array.
        return {self.ROLE: b"modelData"}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role == self.ROLE and index.isValid() and index.row() < len(self.rows):
            return self.rows[index.row()]
        return None

    def update(self, rows):
        old = self.rows
        start = 0
        while start < min(len(old), len(rows)) and old[start]["id"] == rows[start]["id"]:
            start += 1
        end_old, end_new = len(old), len(rows)
        while end_old > start and end_new > start and old[end_old - 1]["id"] == rows[end_new - 1]["id"]:
            end_old -= 1
            end_new -= 1
        if end_old > start:
            self.beginRemoveRows(QModelIndex(), start, end_old - 1)
            self.rows = old[:start] + old[end_old:]
            self.endRemoveRows()
        if end_new > start:
            self.beginInsertRows(QModelIndex(), start, end_new - 1)
            self.rows = self.rows[:start] + rows[start:end_new] + self.rows[start:]
            self.endInsertRows()
        for row, value in enumerate(rows):
            if self.rows[row] != value:
                self.rows[row] = value
                index = self.index(row)
                self.dataChanged.emit(index, index, [self.ROLE])


class Backend(QObject):
    # Each group has its own signal and is only announced when its value really
    # changed. A single catch-all signal made every sync rebuild the whole window
    # (task delegates, drawer, toolbar), and QML kept the discarded copies around.
    changed = Signal()
    listsChanged = Signal()
    selectedChanged = Signal()
    tasksChanged = Signal()
    stateChanged = Signal()
    dispatch = Signal(object)
    message = Signal(str)
    saved = Signal()
    taskCompleted = Signal()
    occurrenceAdded = Signal()
    taskCreated = Signal(str, str, str)
    preferencesChanged = Signal()

    def __init__(self):
        super().__init__()
        self.dispatch.connect(self.deliver, Qt.ConnectionType.QueuedConnection)
        self.ctrl = create_controller(self.dispatch.emit)
        self.settings = create_settings()
        self.spell = Spelling()
        self.settings.connect("changed", self.setting_changed)
        self.accounts = []
        self.rows = []
        self.last_completion = None
        self.cache_missing = False
        self.published = {}
        self.expanded = False
        self.model = TaskModel(self)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.setting_changed()

    @Property(str, constant=True)
    def appId(self):
        return APP_ID

    @Property(str, constant=True)
    def version(self):
        return VERSION

    @Property(bool, notify=changed)
    def nativeLoginAvailable(self):
        return self.ctrl.native_login_available()

    @Property(bool, constant=True)
    def browserLoginAvailable(self):
        return self.ctrl.browser_login_available()

    @Property("QVariantList", notify=changed)
    def browserAccounts(self):
        return [{"id": account.object_path, "email": account.identity}
                for account in self.ctrl.browser_accounts()]

    @Slot()
    def connectGoogle(self):
        self.ctrl.connect_google_async(self._google_changed, self.error)
        self.changed.emit()
        self.publish()

    @Slot(str)
    def disconnectGoogle(self, subject):
        self.ctrl.disconnect_google_async(subject, self._google_changed, self.error)
        self.changed.emit()
        self.publish()

    def _google_changed(self, _result):
        self.changed.emit()
        self.publish()
        self.refresh()

    def setting_changed(self, *_args):
        self.spell.configure(self.settings.get_boolean("spell-check-enabled"),
                             self.settings.get_string("spelling-language"))
        self.configure_timer()
        self.preferencesChanged.emit()
        self.changed.emit()
        self.publish()

    @Property("QVariantMap", notify=preferencesChanged)
    def preferences(self):
        return {key: self.settings.get_value(key).unpack() for key in self.settings.props.settings_schema.list_keys()}

    @Slot(str, "QVariant")
    def setPreference(self, key, value):
        if key == "spelling-language":
            self.settings.set_string(key, str(value))
        elif key == "sync-interval" and int(value) in (0, 5, 15, 30, 60):
            self.settings.set_int(key, int(value))
        elif key in ("show-completed", "sync-on-startup", "restore-last-list", "spell-check-enabled"):
            self.settings.set_boolean(key, bool(value))

    @Property(str, notify=preferencesChanged)
    def spellingLanguage(self):
        return self.spell.language

    @Slot(QObject)
    def highlight(self, quick_document):
        if quick_document:
            self.highlighter = SpellingHighlighter(quick_document.textDocument(), self.spell)
            self.preferencesChanged.connect(self.highlighter.rehighlight)

    @Slot(result="QStringList")
    def dictionaries(self):
        return self.spell.languages

    @Slot(str, result="QVariantList")
    def spellingRanges(self, text):
        return [dict(start=start, end=end) for start, end in self.spell.ranges(text)]

    @Slot(str, bool)
    def acceptWord(self, word, personal):
        self.spell.accept(word, personal)
        self.preferencesChanged.emit()

    @Slot(str, int, result="QVariantMap")
    def spelling(self, text, position):
        return self.spell.at(text, position)

    @Slot(object)
    def deliver(self, callback):
        callback()

    @Property(str, notify=changed)
    def preference(self):
        return self.settings.get_string("interface")

    def configure_timer(self):
        minutes = self.settings.get_int("sync-interval")
        self.timer.stop()
        if minutes:
            self.timer.start(minutes * 60000)

    @Slot(str, result=str)
    def text(self, value):
        return _(value)

    def _sources(self):
        groups = []
        for source, name in [("local", _("On This Device")), *self.accounts]:
            lists = [asdict(x) for x in self.ctrl.get_lists() if x.source == source]
            for row in lists:
                row["canDelete"] = source == "local" or len(lists) > 1
            groups.append(dict(source=source, name=name, lists=lists))
        return groups

    def _selected(self):
        item = self.ctrl.selected_list
        return asdict(item) if item else {"id":"", "source":"", "name":""}

    def _tasks(self):
        return [row for row in self.rows if self.settings.get_boolean("show-completed") or not row["completed"]]

    def _status(self):
        return _("Synchronizing tasks…") if any(self.ctrl.is_syncing(source) for source, _name in self.accounts) else ""

    def _empty_message(self):
        item = self.ctrl.selected_list
        if item is None:
            return _("Select a List to View Tasks") if self.ctrl.get_lists() else _("Create a List to Get Started")
        if self.cache_missing:
            if self.ctrl.is_syncing(item.source):
                return _("Synchronizing tasks…")
            return _("No local copy is available. Refresh to synchronize.")
        return _("This List Has No Tasks") if self.settings.get_boolean("show-completed") else _("No Pending Tasks")

    def publish(self):
        """Announce only the groups whose values differ from what QML already has."""
        groups = {
            # Apart from the lists: choosing one must not rebuild the drawer and drop its focus.
            self.listsChanged: dict(sources=self._sources()),
            self.selectedChanged: dict(selected=self._selected()),
            self.tasksChanged: self._task_summary(),
            self.stateChanged: dict(busy=self.ctrl.has_pending_operations, status=self._status(),
                                    emptyMessage=self._empty_message()),
        }
        for signal, values in groups.items():
            changed = any(self.published.get(key, self) != value for key, value in values.items())
            self.published.update(values)
            if changed:
                signal.emit()

    def _task_summary(self):
        tasks = self._tasks()
        pending = [row for row in tasks if not row["completedGroup"]]
        completed = [row for row in tasks if row["completedGroup"]]
        rows = pending
        if completed:
            rows = pending + [COMPLETED_HEADER] + (completed if self.expanded else [])
        self.model.update(rows)
        return dict(tasks=tasks, completedCount=len(completed),
                    canChooseParent=any(not row["pending"] and not row["parent"] and not row["assigned"]
                                        for row in tasks))

    @Property(QObject, constant=True)
    def taskModel(self):
        return self.model

    @Slot(bool)
    def setExpanded(self, expanded):
        if expanded != self.expanded:
            self.expanded = expanded
            self.publish()

    @Property(int, notify=tasksChanged)
    def completedCount(self):
        return self._value("completedCount")

    @Property(bool, notify=tasksChanged)
    def canChooseParent(self):
        return self._value("canChooseParent")

    def _value(self, key):
        if key not in self.published:
            self.publish()
        return self.published[key]

    @Property("QVariantList", notify=listsChanged)
    def sources(self):
        return self._value("sources")

    @Property("QVariantMap", notify=selectedChanged)
    def selected(self):
        return self._value("selected")

    @Property("QVariantList", notify=tasksChanged)
    def tasks(self):
        return self._value("tasks")

    @Property(bool, notify=stateChanged)
    def busy(self):
        # Read live: tests and dialogs poll it while operations start and finish.
        return self.ctrl.has_pending_operations

    @Property(str, notify=stateChanged)
    def status(self):
        return self._value("status")

    @Property(str, notify=stateChanged)
    def emptyMessage(self):
        return self._value("emptyMessage")

    def error(self, error):
        self.publish()
        self.message.emit(operation_error(error))

    def sync_error(self, error):
        self.reload()
        self.error(error)

    def present_tasks(self, tasks):
        active, completed = partition_tasks(tasks)
        by_id = {item.id: item for item in tasks}
        # The indentation already shows the parent; screen readers get it in words.
        return [dict(asdict(item), depth=depth, subtitle=task_subtitle(item, by_id, show_parent=not depth),
                     description=task_subtitle(item, by_id),
                     completedGroup=is_completed)
                for group, is_completed in ((active, False), (completed, True))
                for item, depth in group]

    def restore(self):
        if self.ctrl.selected_list or not self.settings.get_boolean("restore-last-list"):
            return
        source = self.settings.get_string("last-source")
        list_id = self.settings.get_string("last-list-id")
        if any(x.source == source and x.id == list_id for x in self.ctrl.get_lists()):
            self.ctrl.select_list(list_id, source)

    def reload(self, *_args):
        self.restore()
        item = self.ctrl.selected_list
        self.publish()
        if item is None:
            self.rows = []
            self.publish()
            return
        self.cache_missing = False
        if item.source != "local":
            snapshot = self.ctrl.cached_tasks(item)
            self.cache_missing = snapshot is None
            self.rows = self.present_tasks(snapshot or [])
            self.publish()
            return
        def loaded(tasks):
            if item == self.ctrl.selected_list:
                self.rows = self.present_tasks(tasks)
                self.publish()
        self.ctrl.get_tasks_async(item, loaded, self.error)
        self.publish()

    @Slot()
    def refresh(self, synchronize=True):
        def found(accounts):
            self.accounts = accounts
            self.reload()
            for source, _name in accounts if synchronize else ():
                self.ctrl.sync_account_async(source, self.reload, self.reload, self.sync_error)
        self.ctrl.discover_remote_async(found, self.error)
        self.publish()

    @Slot(str, str)
    def select(self, source, list_id):
        self.ctrl.select_list(list_id, source)
        self.settings.set_string("last-list-id", list_id)
        self.settings.set_string("last-source", source)
        self.reload()

    @Slot(result="QStringList")
    def repeatLabels(self):
        return list(labels())

    @Slot(str, str)
    def copyTask(self, title, notes):
        QGuiApplication.clipboard().setText(task_clipboard_text(title, notes))

    @Slot(str, "QVariantMap")
    def apply(self, action, data):
        selected = self.ctrl.selected_list
        title = data.get("title", "")
        task_id = data.get("id", "")
        def completed(*args):
            if action == "createList":
                new_list = args[0]
                self.settings.set_string("last-source", new_list.source)
                self.settings.set_string("last-list-id", new_list.id)
            if action == "create":
                self.taskCreated.emit(selected.source, selected.id, title)
            if action == "complete" and data.get("completed"):
                if args[0].recurrence:
                    self.occurrenceAdded.emit()
                else:
                    self.last_completion = (selected, task_id)
                    self.taskCompleted.emit()
            self.saved.emit()
            self.reload()
        callbacks = (completed, self.error)
        if action == "createList":
            self.ctrl.create_list_async(title, data["source"], *callbacks)
        elif action in ("renameList", "deleteList"):
            item = next((x for x in self.ctrl.get_lists() if x.id == task_id and x.source == data["source"]), None)
            if item and action == "renameList":
                self.ctrl.rename_list_async(item, title, *callbacks)
            elif item:
                self.ctrl.delete_list_async(item, *callbacks)
        elif selected and action == "edit":
            self.ctrl.update_task_async(selected, task_id, title, data.get("notes"),
                                        data.get("due") or None, *callbacks,
                                        recurrence=data.get("recurrence"))
        elif selected:
            operations = {
                "create": (self.ctrl.create_task_async, (title,)),
                "delete": (self.ctrl.delete_task_async, (task_id,)),
                "reparent": (self.ctrl.reparent_draft_async, (task_id, data.get("destination"))),
                "promote": (self.ctrl.promote_draft_async, (task_id,)),
                "complete": (self.ctrl.set_completed_async, (task_id, data.get("completed"))),
                "subtask": (self.ctrl.create_subtask_async, (task_id, title)),
            }
            if action == "move":
                target = next((x for x in self.ctrl.get_lists() if x.id == data.get("destination") and x.source == selected.source), None)
                if target:
                    self.ctrl.move_task_async(selected, task_id, target, *callbacks)
            elif action in operations:
                method, args = operations[action]
                method(selected, *args, *callbacks)
        self.publish()

    @Slot()
    def undoCompletion(self):
        if self.last_completion:
            item, task_id = self.last_completion
            self.last_completion = None
            self.ctrl.set_completed_async(item, task_id, False, self.reload, self.error)

    @Slot(str, bool, bool, result=str)
    def switchGui(self, value, dirty, confirmed):
        outcome = change_interface(self.settings, "qt", value, dirty=dirty,
                                   pending=self.busy, confirmed=confirmed)
        if outcome == "restart":
            request_restart()
            QGuiApplication.quit()
        return outcome


def use_breeze_icons(theme, desktop, dark):
    """Use Breeze for the KDE icon names outside Plasma.

    Outside Plasma the theme is usually Adwaita, which lacks names such as
    configure or help-about. The KDE extension ships the Breeze icons the
    interface uses, so they also show on GNOME and in the Flatpak sandbox.
    """
    breeze = "breeze-dark" if dark else "breeze"
    QIcon.setFallbackThemeName(breeze)
    if not theme or "KDE" not in desktop.upper().split(":"):
        QIcon.setThemeName(breeze)


def run(argv, ready):
    qml_dirs = [Path(path) for path in os.environ.get("QML_IMPORT_PATH", "").split(os.pathsep) if path]
    qml_dirs.append(Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.QmlImportsPath)))
    if not os.environ.get("QT_QUICK_CONTROLS_STYLE") and any(
        (folder / "org/kde/desktop/qmldir").is_file() for folder in qml_dirs
    ):
        QQuickStyle.setStyle("org.kde.desktop")
    app = QApplication(argv)
    if not os.environ.get("QT_STYLE_OVERRIDE") and "Breeze" in QStyleFactory.keys():
        app.setStyle("Breeze")
    icon_paths = QIcon.themeSearchPaths()
    for directory in QStandardPaths.standardLocations(QStandardPaths.StandardLocation.GenericDataLocation):
        icons = Path(directory) / "icons"
        if icons.is_dir() and str(icons) not in icon_paths:
            icon_paths.append(str(icons))
    QIcon.setThemeSearchPaths(icon_paths)
    use_breeze_icons(QIcon.themeName(), os.environ.get("XDG_CURRENT_DESKTOP", ""),
                     app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    app.setApplicationName("GTasks")
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QIcon.fromTheme(APP_ID))
    engine = QQmlApplicationEngine()
    def activate():
        for window in engine.rootObjects():
            window.show()
            window.requestActivate()
    identity = ApplicationIdentity(activate)
    if not identity.register():
        ready()
        return 0
    backend = Backend()
    localizer = Localizer(engine)
    try:
        # Kirigami Addons translate their own labels with the KI18n functions.
        engine.rootContext().setContextObject(localizer)
        engine.rootContext().setContextProperty("backend", backend)
        engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("qml") / "Main.qml")))
        if not engine.rootObjects():
            raise RuntimeError("Kirigami application window failed to load")
        ready()
        backend.reload()
        backend.refresh(backend.settings.get_boolean("sync-on-startup"))
        return app.exec()
    finally:
        shiboken6.delete(engine)
        backend.ctrl.close()
        backend.spell.close()
