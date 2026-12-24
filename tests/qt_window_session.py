"""Run the installed QML controls against a private data directory."""
import sys
import tempfile
import traceback
import os
from pathlib import Path

from PySide6.QtCore import QMetaObject, QObject, QTimer
from PySide6.QtGui import QGuiApplication
from gtasks.repositories.sqlite import SQLiteTaskRepository
from gtasks_qt.application import run


def find_item(item, name):
    if item.objectName() == name:
        return item
    for child in item.childItems():
        match = find_item(child, name)
        if match:
            return match


def exercise():
    try:
        assert "gi.repository.Gtk" not in sys.modules
        window = next(w for w in QGuiApplication.topLevelWindows() if w.objectName() == "mainWindow")
        create = find_item(window.contentItem(), "createListButton")
        assert create is not None and create.isVisible()
        assert QMetaObject.invokeMethod(create, "clicked")
        dialog = window.findChild(QObject, "nameDialog")
        assert dialog.property("visible")
        entry = window.findChild(QObject, "nameField")
        assert entry.setProperty("text", "QML test list")
        save = window.findChild(QObject, "saveName")
        assert QMetaObject.invokeMethod(save, "clicked")
        QTimer.singleShot(30, check_saved)
    except Exception:
        traceback.print_exc()
        QGuiApplication.exit(1)


def check_saved():
    storage = SQLiteTaskRepository(Path(os.environ["XDG_DATA_HOME"]) / "gtasks/tasks.db")
    saved = next((item for item in storage.list_lists() if item.name == "QML test list"), None)
    if saved:
        QTimer.singleShot(100, lambda: check_choosing_leaves_preferences(saved.id))
    else:
        QTimer.singleShot(30, check_saved)


def check_choosing_leaves_preferences(list_id):
    try:
        window = next(w for w in QGuiApplication.topLevelWindows() if w.objectName() == "mainWindow")
        window.showPreferences()
        assert window.title() != "QML test list"
        # Walking the item tree here crashes older PySide6: opening a page discards
        # items whose Python wrappers are still alive. Emit what a click emits.
        window.findChild(QObject, "listsDrawer").selected.emit("local", list_id)
        assert window.title() == "QML test list", window.title()
        QGuiApplication.exit(0)
    except Exception:
        traceback.print_exc()
        QGuiApplication.exit(1)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as data:
        os.environ["XDG_DATA_HOME"] = data
        def ready():
            QTimer.singleShot(100, exercise)
            QTimer.singleShot(5000, lambda: QGuiApplication.exit(2))
        sys.exit(run(["gtasks"], ready))
