import os
import signal
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from gtasks.launcher import preferred_interface, _qt_result
from gtasks.preferences import change_interface


class SelectionTests(unittest.TestCase):
    def test_desktop_selection(self):
        for desktop, expected in [("ubuntu:GNOME", "gtk"), ("kDe:Plasma", "qt"),
                                  ("", "gtk"), ("other", "gtk")]:
            self.assertEqual(preferred_interface("auto", desktop), expected)
            for preference in ("gtk", "qt"):
                self.assertEqual(preferred_interface(preference, desktop), preference)

    def test_failed_startup_and_runtime_exit(self):
        self.assertTrue(_qt_result(-signal.SIGABRT, b"").startup_failed)
        self.assertFalse(_qt_result(-signal.SIGABRT, b"R").startup_failed)
        self.assertEqual(_qt_result(7, b"R").code, 7)
        self.assertTrue(_qt_result(0, b"RS").restart)

    def test_confirmation_and_active_operations(self):
        settings = Mock()
        with patch("gtasks.launcher.effective_interface", return_value="qt"):
            self.assertEqual(change_interface(settings, "gtk", "qt"), "confirm")
            for blocked in ({"dirty": True}, {"pending": True}):
                self.assertEqual(change_interface(settings, "gtk", "qt", confirmed=True, **blocked), "blocked")
            settings.set_string.assert_not_called()
            self.assertEqual(change_interface(settings, "gtk", "qt", confirmed=True), "restart")
            settings.sync.assert_called_once()

    @unittest.skipUnless(os.getenv("GTASKS_TEST_QT"), "Requires Qt and Kirigami")
    def test_qml_startup_and_exit(self):
        command = """from gtasks_qt.application import run
from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication
import sys
def ready():
    assert 'gi.repository.Gtk' not in sys.modules
    QTimer.singleShot(50, QGuiApplication.quit)
raise SystemExit(run(['gtasks'], ready))"""
        subprocess.run([sys.executable, "-c", command], check=True, timeout=15)
