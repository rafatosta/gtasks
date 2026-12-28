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


if __name__ == "__main__":
    unittest.main()
