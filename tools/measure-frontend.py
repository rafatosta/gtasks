"""Measure the first event-loop turn after activating a native GTasks window."""
import argparse
from pathlib import Path
import sys
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("interface", choices=("gtk", "qt"))
args = parser.parse_args()
sys.path.insert(0, str(Path.cwd()))
start = time.monotonic()


def report():
    fields = Path("/proc/self/smaps_rollup").read_text().splitlines()
    maps = Path("/proc/self/maps").read_text()
    print(f"{time.monotonic() - start:.3f} s")
    print("\n".join(line for line in fields if line.startswith(("Rss:", "Pss:"))))
    print("GTK4:", "libgtk-4.so" in maps, "Qt6:", "libQt6Gui.so" in maps)


if args.interface == "gtk":
    from gtasks.application import GTasksApplication
    from gi.repository import GLib

    app = GTasksApplication()

    def measured():
        report()
        app.activate_action("quit", None)
        return GLib.SOURCE_REMOVE

    app.connect_after("activate", lambda *_: GLib.idle_add(measured))
    raise SystemExit(app.run(["gtasks"]))
else:
    from gtasks_qt.application import run
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication

    def measured():
        report()
        QGuiApplication.quit()

    raise SystemExit(run(["gtasks"], lambda: QTimer.singleShot(0, measured)))
