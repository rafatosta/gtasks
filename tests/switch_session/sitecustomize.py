"""Drive the Qt side of the opt-in process replacement test."""
import sys

if sys.orig_argv[1:3] == ["-m", "gtasks.qt_worker"]:
    import os
    from pathlib import Path
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication
    from gtasks_qt import application

    original_run = application.run

    def run(argv, ready):
        def started():
            ready()
            window = QGuiApplication.topLevelWindows()[0]
            from PySide6.QtQml import qmlContext
            backend = qmlContext(window).contextProperty("backend")

            def change():
                if backend.busy:
                    QTimer.singleShot(10, change)
                    return
                assert "gi.repository.Gtk" not in sys.modules
                assert any(row["name"] == "Switch test" for row in backend.sources[0]["lists"])
                assert backend.switchGui("gtk", True, True) == "blocked"
                assert backend.switchGui("gtk", False, False) == "confirm"
                assert backend.preference == "qt"
                with Path(os.environ["SWITCH_TRACE"]).open("a") as out:
                    out.write(f"qt {os.getpid()}\n")
                assert backend.switchGui("gtk", False, True) == "restart"
            QTimer.singleShot(100, change)
        return original_run(argv, started)

    application.run = run
