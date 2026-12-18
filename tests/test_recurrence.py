from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from gtasks.repositories.memory import InMemoryTaskRepository
from gtasks.repositories.registry import RepositoryRegistry
from gtasks.repositories.sqlite import SQLiteTaskRepository
from gtasks.services.task_service import TaskService


class RecurrenceTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "tasks.db"
        self.repository = SQLiteTaskRepository(self.path)
        self.service = TaskService(RepositoryRegistry({"local": self.repository}))
        self.list = self.service.create_list("Reminders")

    def test_monthly_anchor_survives_restart_and_short_month(self):
        task = self.service.create_task(self.list, "Review")
        self.service.update_task(self.list, task.id, task.title, "Notes", "2028-01-31", recurrence="monthly")
        with ThreadPoolExecutor(2) as workers:
            list(workers.map(lambda _: SQLiteTaskRepository(self.path).set_completed(
                self.list.id, task.id, True), range(2)))
        restarted = SQLiteTaskRepository(self.path)
        finished, following = restarted.list_tasks(self.list.id)
        self.assertTrue(finished.completed)
        self.assertEqual((following.due, following.notes, following.recurrence_day), ("2028-02-29", "Notes", 31))
        restarted.set_completed(self.list.id, following.id, True)
        self.assertEqual(restarted.list_tasks(self.list.id)[-1].due, "2028-03-31")

    def test_reopening_an_old_occurrence_leaves_the_series_intact(self):
        task = self.service.create_task(self.list, "Review")
        self.service.update_task(self.list, task.id, task.title, "", "2026-10-03", recurrence="weekly")
        self.service.set_completed(self.list, task.id, True)
        self.service.set_completed(self.list, task.id, False)
        self.service.set_completed(self.list, task.id, True)
        finished, following = self.repository.list_tasks(self.list.id)
        self.assertEqual(finished.recurrence, "")
        self.assertEqual(following.due, "2026-10-10")

    def test_rule_requires_date_and_rejects_google(self):
        task = self.service.create_task(self.list, "Review")
        with self.assertRaises(ValueError):
            self.service.update_task(self.list, task.id, task.title, "", None, recurrence="daily")
        remote = InMemoryTaskRepository("google:example")
        remote_list = remote.create_list("Google")
        service = TaskService(RepositoryRegistry({"local": self.repository, "google:example": remote}))
        with self.assertRaises(ValueError):
            service.update_task(remote_list, task.id, "Review", "", "2026-10-03", recurrence="weekly")

    def test_disable_recurrence_and_remove_date(self):
        task = self.service.create_task(self.list, "Review")
        self.service.update_task(self.list, task.id, task.title, "", "2026-10-03", recurrence="yearly")
        self.service.update_task(self.list, task.id, task.title, "", None, recurrence="")
        self.service.set_completed(self.list, task.id, True)
        self.assertEqual(len(self.repository.list_tasks(self.list.id)), 1)
