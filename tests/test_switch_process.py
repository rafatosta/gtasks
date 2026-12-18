import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(os.environ.get("GTASKS_TEST_SWITCH") == "1",
                     "Requires GTK 4, libadwaita 1.8, Qt, Kirigami, a display and a session bus")
class ProcessSwitchTest(unittest.TestCase):
    def test_confirmed_round_trip(self):
        root = Path(__file__).resolve().parents[1]
        fixture = root / "tests/switch_session"
        with tempfile.TemporaryDirectory() as folder:
            from gtasks.repositories.sqlite import SQLiteTaskRepository
            database = Path(folder, "gtasks/tasks.db")
            store = SQLiteTaskRepository(database)
            task_list = store.create_list("Switch test")
            task = store.create_task(task_list.id, "Preserve through restart")
            trace = Path(folder, "events")
            subprocess.run(["glib-compile-schemas", "--strict", "--targetdir", folder,
                            str(root / "data")], check=True)
            env = dict(os.environ, GSETTINGS_BACKEND="keyfile", GSETTINGS_SCHEMA_DIR=folder,
                       GTASKS_DEVELOPMENT="1", XDG_CURRENT_DESKTOP="GNOME",
                       XDG_CONFIG_HOME=folder, XDG_DATA_HOME=folder, SWITCH_TRACE=str(trace),
                       PYTHONPATH=os.pathsep.join((str(fixture), str(root), os.getenv("PYTHONPATH", ""))))
            subprocess.run([sys.executable, str(fixture / "scenario.py")],
                           cwd=root, env=env, timeout=20, check=True)
            gtk, qt, restored = [line.split() for line in trace.read_text().splitlines()]
            self.assertEqual([gtk[0], qt[0], restored[0]], ["gtk", "qt", "restored"])
            self.assertEqual(gtk[1], restored[1])
            self.assertNotEqual(gtk[1], qt[1])
            self.assertFalse(Path("/proc", qt[1]).exists())
            self.assertEqual(SQLiteTaskRepository(database).list_tasks(task_list.id), [task])
