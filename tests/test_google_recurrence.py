from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gtasks.models.google_account import GoogleAccount
from gtasks.models.task_list import TaskList
from gtasks.repositories.cache import RemoteTaskCache
from gtasks.repositories.google import GoogleTasksRepository
from gtasks.repositories.memory import InMemoryTaskRepository
from gtasks.repositories.registry import RepositoryRegistry
from gtasks.services.task_service import TaskService


class GoogleRecurrenceTest(unittest.TestCase):
    def test_edit_sync_advance_and_stop_a_google_series(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "tasks.db"
            account = GoogleAccount("account", "user@example.org", "/account")
            remote = GoogleTasksRepository(account, None)
            task_list = TaskList("list", "Work", account.source)
            record = {"id": "task", "title": "Review", "status": "needsAction",
                      "due": "2028-01-31T00:00:00.000Z", "notes": ""}
            def request(method, path, payload=None, params=None):
                if method == "PATCH":
                    record.update(payload)
                return record.copy()

            def service():
                cache = RemoteTaskCache(path)
                registry = RepositoryRegistry({"local": InMemoryTaskRepository()}, cache=cache)
                registry.register_remote([(account.source, account.identity, remote)])
                cache.replace_lists(account.source, [task_list])
                cache.replace_tasks(task_list, [remote.get_task(task_list.id, "task")])
                return TaskService(registry)

            with patch.object(remote, "_request", side_effect=request) as send:
                first = service()
                first.update_task(task_list, "task", "Review plans", "New notes",
                                  "2028-01-31", recurrence="monthly")
                restarted = service()
                self.assertEqual(restarted.cached_tasks(task_list)[0].recurrence, "monthly")
                reopened = restarted.set_completed(task_list, "task", True)
                self.assertEqual((reopened.id, reopened.due, reopened.completed), ("task", "2028-02-29", False))
                self.assertEqual(record["title"], "Review plans")
                self.assertEqual(record["notes"], "New notes")
                self.assertEqual(record["due"], "2028-02-29T00:00:00.000Z")
                self.assertTrue(all(call.args[0] != "POST" for call in send.call_args_list))
                record["due"] = "2028-03-31T00:00:00.000Z"
                with self.assertRaisesRegex(ValueError, "date changed"):
                    restarted.set_completed(task_list, "task", True)
                self.assertEqual(record["due"], "2028-03-31T00:00:00.000Z")
                restarted.update_task(task_list, "task", "Review plans", "", None, recurrence="")
                self.assertTrue(restarted.set_completed(task_list, "task", True).completed)
