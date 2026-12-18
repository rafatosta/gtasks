"""Capture the real Kirigami window with the same fictional tasks as the GTK gallery."""
import argparse
from dataclasses import asdict
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def capture(language, folder):
    catalog = folder / "locale" / language / "LC_MESSAGES/gtasks.mo"
    catalog.parent.mkdir(parents=True)
    if language == "pt_BR":
        subprocess.run(["msgfmt", "-o", catalog, ROOT / "po/pt_BR.po"], check=True)
    subprocess.run(["glib-compile-schemas", "--targetdir", folder, ROOT / "data"], check=True)
    os.environ.update(GTASKS_LOCALEDIR=str(folder / "locale"), LANGUAGE=language, LC_ALL=language + ".UTF-8",
                      GSETTINGS_BACKEND="memory", GSETTINGS_SCHEMA_DIR=str(folder),
                      XDG_DATA_HOME=str(folder), XDG_CONFIG_HOME=str(folder))

    from PySide6.QtCore import QLocale, QObject, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import qmlContext
    from gtasks.controllers.task_controller import TaskController
    from gtasks_qt import application
    from screenshot_data import create_demo

    import locale
    locale.setlocale(locale.LC_TIME, language + ".UTF-8")
    QLocale.setDefault(QLocale(language))
    service, source, trip, tickets = create_demo(language, folder)
    application.create_controller = lambda dispatch: TaskController(service, dispatch)
    settings = application.create_settings()
    settings.set_boolean("sync-on-startup", False)
    settings.set_boolean("spell-check-enabled", False)
    output = ROOT / "data/screenshots"

    def ready():
        window = next(w for w in QGuiApplication.topLevelWindows() if w.title() == "GTasks")
        window.resize(900, 640)
        backend = qmlContext(window).contextProperty("backend")
        backend.select(source, trip.id)
        def save(scene):
            path = output / f"plasma-{scene}-{language}.png"
            if not window.grabWindow().save(str(path)):
                raise OSError(path)
            print(path, flush=True)
        def tasks():
            save("tasks")
            window.edit("edit", asdict(tickets))
            QTimer.singleShot(450, editor)
        def editor():
            save("editor")
            window.findChild(QObject, "taskEditor").close()
            window.resize(420, 640)
            window.findChild(QObject, "tasksPage").setProperty("showingTasks", True)
            QTimer.singleShot(450, compact)
        def compact():
            save("compact")
            QGuiApplication.quit()
        QTimer.singleShot(600, tasks)
    return application.run(["gtasks"], ready)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", required=True, choices=("en_US", "pt_BR"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="gtasks-plasma-") as temporary:
        sys.exit(capture(args.language, Path(temporary)))
