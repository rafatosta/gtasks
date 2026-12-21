import os
import subprocess
import sys
import textwrap
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ShutdownTests(unittest.TestCase):
    def test_slow_sync_does_not_keep_closed_app_alive(self):
        # Discovery stands for a Google or GNOME Online Accounts call that hangs.
        script = textwrap.dedent("""
            import threading
            from gtasks.controllers.task_controller import TaskController
            from gtasks.repositories.memory import InMemoryTaskRepository
            from gtasks.repositories.registry import RepositoryRegistry
            from gtasks.services.task_service import TaskService

            started = threading.Event()
            def discover():
                started.set()
                threading.Event().wait(60)
                return []
            registry = RepositoryRegistry({"local": InMemoryTaskRepository()}, discover_remote=discover)
            controller = TaskController(TaskService(registry))
            controller.discover_remote_async(print, print)
            started.wait(5)
            controller.close()
        """)
        start = time.monotonic()
        subprocess.run([sys.executable, "-c", script], cwd=ROOT, check=True, timeout=30,
                       env={**os.environ, "PYTHONPATH": str(ROOT)})
        self.assertLess(time.monotonic() - start, 10)


@unittest.skipUnless(os.getenv("GTASKS_TEST_QT"), "Requires Qt")
class TaskModelTests(unittest.TestCase):
    def test_updates_only_touch_changed_rows(self):
        from PySide6.QtCore import QCoreApplication
        from gtasks_qt.application import TaskModel

        QCoreApplication.instance() or QCoreApplication([])
        model = TaskModel()
        events = []
        model.rowsInserted.connect(lambda _p, first, last: events.append(("insert", first, last)))
        model.rowsRemoved.connect(lambda _p, first, last: events.append(("remove", first, last)))
        model.dataChanged.connect(lambda first, last, _roles: events.append(("change", first.row())))
        model.modelReset.connect(lambda: events.append(("reset",)))
        rows = lambda *ids: [{"id": value, "title": value} for value in ids]

        model.update(rows("a", "b", "c"))
        self.assertEqual(events, [("insert", 0, 2)])
        events.clear()
        model.update(rows("a", "b", "c"))
        self.assertEqual(events, [])
        model.update([{"id": "a", "title": "a"}, {"id": "b", "title": "B"}, {"id": "c", "title": "c"}])
        self.assertEqual(events, [("change", 1)])
        events.clear()
        model.update(rows("a", "x", "b", "c"))
        self.assertEqual(events, [("insert", 1, 1), ("change", 2)])
        events.clear()
        model.update(rows("a", "c"))
        self.assertEqual(events, [("remove", 1, 2)])
        self.assertEqual([row["id"] for row in model.rows], ["a", "c"])
        model.update(rows("c", "a", "d"))
        self.assertEqual([row["id"] for row in model.rows], ["c", "a", "d"])
        self.assertEqual(model.rowCount(), 3)


if __name__ == "__main__":
    unittest.main()
